"""Ask for the link and the family, then confirm the model the device reports."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

import probatio
from eletechsup_modbus_library import (
    DeviceFamily,
    DeviceProfile,
    families,
    family_for,
    profile_for_product_id,
    profiles_for_family,
    require_profile,
)
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_DEVICE, CONF_HOST, CONF_PORT
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    SerialPortSelector,
    TextSelector,
)
from modbus_connection import ModbusConnectionError, ModbusError, ModbusExceptionError
from probatio import Schema

from .const import (
    CONF_BAUDRATE,
    CONF_FAMILY,
    CONF_MODEL,
    CONF_PARITY,
    CONF_STOPBITS,
    CONF_TYPE,
    CONF_UNIT_ID,
    CONF_VARIANT,
    DEFAULT_BAUDRATE,
    DEFAULT_UNIT_ID,
    DOMAIN,
    PARITY_OPTIONS,
    STOPBIT_OPTIONS,
    TYPE_SERIAL,
    TYPE_TCP,
)
from .helpers import (
    async_read_product_id,
    create_link_label,
    create_title,
    create_unique_id,
    held_serial_links,
    present_serial_ports,
    same_device_under_another_path,
    serial_port_exists,
    yaml_hub_for,
    yaml_hubs_using,
)
from .transports import TRANSPORTS, Transport

if TYPE_CHECKING:
    from collections.abc import Mapping

_LOGGER = logging.getLogger(__name__)


def _number(minimum: int, maximum: int) -> probatio.All[int]:
    """A boxed number field with hard bounds, handed back as an int."""
    return probatio.All(
        NumberSelector(NumberSelectorConfig(mode=NumberSelectorMode.BOX, min=minimum, max=maximum)),
        probatio.Coerce(int),
    )


def _select(options: list[str]) -> SelectSelector:
    """A dropdown of the given options."""
    return SelectSelector(SelectSelectorConfig(options=options, mode=SelectSelectorMode.DROPDOWN))


def _family_selector() -> SelectSelector:
    """Let the user name the family; its labels come from the translations."""
    return SelectSelector(
        SelectSelectorConfig(
            options=list(families()),
            mode=SelectSelectorMode.DROPDOWN,
            translation_key=CONF_FAMILY,
        )
    )


def _type_selector() -> SelectSelector:
    """Let the user say how the module is reached; the labels are translated."""
    return SelectSelector(
        SelectSelectorConfig(
            options=list(TRANSPORTS),
            mode=SelectSelectorMode.DROPDOWN,
            translation_key=CONF_TYPE,
        )
    )


def _user_schema() -> Schema:
    """The first step: the family and the way to reach the module."""
    return Schema(
        {
            probatio.Required(CONF_FAMILY): _family_selector(),
            probatio.Required(CONF_TYPE): _type_selector(),
        }
    )


def _link_fields(transport: Transport, family: DeviceFamily) -> dict[Any, Any]:
    """The connection fields of a transport and the bus address.

    The family is needed for the baud rate list and the address bounds: both are
    family facts, and the flow asks for the family before this form for that
    reason.
    """
    fields: dict[Any, Any] = {}
    if transport.key == TYPE_SERIAL:
        fields[probatio.Required(CONF_DEVICE)] = SerialPortSelector()
        # The front end sends a selector both as the option string and as a
        # number, and probatio validates defaults like any other value, so the
        # string first.
        fields[probatio.Required(CONF_BAUDRATE, default=str(DEFAULT_BAUDRATE))] = probatio.All(
            probatio.Coerce(str),
            _select([str(rate) for rate in family.baudrates]),
            probatio.Coerce(int),
        )
        fields[probatio.Required(CONF_PARITY, default=transport.defaults[CONF_PARITY])] = _select(
            list(PARITY_OPTIONS)
        )
        fields[probatio.Required(CONF_STOPBITS, default=str(transport.defaults[CONF_STOPBITS]))] = (
            probatio.All(
                probatio.Coerce(str),
                _select([str(stopbits) for stopbits in STOPBIT_OPTIONS]),
                probatio.Coerce(int),
            )
        )
    else:
        fields[probatio.Required(CONF_HOST)] = TextSelector()
        fields[probatio.Required(CONF_PORT, default=transport.defaults[CONF_PORT])] = _number(
            1, 65535
        )
    fields[probatio.Required(CONF_UNIT_ID, default=DEFAULT_UNIT_ID)] = _number(
        family.min_address, family.max_address
    )
    return fields


def _link_schema(transport: Transport, family: str) -> Schema:
    """The form that collects the link to the module."""
    return Schema(_link_fields(transport, family_for(family)))


def _reconfigure_schema(transport: Transport, family: str) -> Schema:
    """The form that changes the link of an existing entry."""
    return Schema(_link_fields(transport, family_for(family)))


def _model_schema(family: str, default_model: str | None, variants: tuple[str, ...]) -> Schema:
    """The model step: the models of the family, and the variant if it has any.

    ``default_model`` is the model found from the product ID, or the one the user
    already chose when the form is shown again for another variant set.
    """
    models = [profile.model for profile in profiles_for_family(family)]
    marker = (
        probatio.Required(CONF_MODEL)
        if default_model is None
        else probatio.Required(CONF_MODEL, default=default_model)
    )
    fields: dict[Any, Any] = {marker: _select(models)}
    if variants:
        fields[probatio.Required(CONF_VARIANT)] = _select(list(variants))
    return Schema(fields)


class EletechsupConfigFlow(ConfigFlow, domain=DOMAIN):
    """Collect the link and the family, then confirm the model read from the device."""

    VERSION = 1
    MINOR_VERSION = 1

    def __init__(self) -> None:
        """Start with nothing read yet."""
        self._link: dict[str, Any] = {}
        # The family and the product ID are filled by the steps before they are used.
        self._family = ""
        self._product_id = 0
        self._proposed_profile: DeviceProfile | None = None

    async def async_step_user(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Ask for the family and the way to reach the module."""
        if user_input is not None:
            self._family = str(user_input[CONF_FAMILY])
            return await self._async_step_link(TRANSPORTS[user_input[CONF_TYPE]], None)
        return self.async_show_form(step_id="user", data_schema=_user_schema())

    async def async_step_serial(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Collect the serial link of the chosen family."""
        return await self._async_step_link(TRANSPORTS[TYPE_SERIAL], user_input)

    async def async_step_tcp(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Collect the network link of the chosen family."""
        return await self._async_step_link(TRANSPORTS[TYPE_TCP], user_input)

    async def _async_step_link(
        self, transport: Transport, user_input: dict[str, Any] | None
    ) -> ConfigFlowResult:
        """Validate the link with a real read, then move on to the model."""
        errors: dict[str, str] = {}
        placeholders: dict[str, str] = {}
        if user_input is not None:
            data = {CONF_TYPE: transport.key, CONF_FAMILY: self._family, **user_input}
            await self.async_set_unique_id(create_unique_id(data))
            self._abort_if_unique_id_configured()
            errors, placeholders = await self._async_check(data)
            if not errors:
                self._link = data
                self._proposed_profile = profile_for_product_id(data[CONF_FAMILY], self._product_id)
                return await self.async_step_model()
        schema = _link_schema(transport, self._family)
        return self.async_show_form(
            step_id=transport.key,
            data_schema=(
                schema
                if user_input is None
                else self.add_suggested_values_to_schema(schema, user_input)
            ),
            errors=errors,
            description_placeholders=placeholders or None,
        )

    async def async_step_model(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Confirm the model of the family, or choose another one."""
        if user_input is None:
            return self._show_model_form()
        chosen = require_profile(user_input[CONF_MODEL])
        if chosen.variants != self._variants():
            self._proposed_profile = chosen
            return self._show_model_form()
        data = {**self._link, CONF_MODEL: chosen.model}
        if chosen.variants:
            data[CONF_VARIANT] = user_input[CONF_VARIANT]
        return self.async_create_entry(title=create_title(chosen.model, data), data=data)

    def _show_model_form(self) -> ConfigFlowResult:
        """Ask for the model, pre-filled with the one the product ID points at."""
        proposed = self._proposed_profile
        family = str(self._link[CONF_FAMILY])
        return self.async_show_form(
            step_id="model",
            data_schema=_model_schema(
                family,
                proposed.model if proposed is not None else None,
                self._variants(),
            ),
            description_placeholders={"product_id": str(self._product_id)},
        )

    def _variants(self) -> tuple[str, ...]:
        """The variants the form on screen was built for."""
        return () if self._proposed_profile is None else self._proposed_profile.variants

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the link settings or the bus address of an existing entry."""
        entry: ConfigEntry = self._get_reconfigure_entry()
        transport = TRANSPORTS[entry.data[CONF_TYPE]]
        errors: dict[str, str] = {}
        placeholders: dict[str, str] = {}
        if user_input is not None:
            data = {CONF_TYPE: transport.key, **user_input}
            unique_id = create_unique_id(data)
            if self._another_entry_owns(unique_id, entry):
                return self.async_abort(reason="already_configured")
            errors, placeholders = await self._async_check(data)
            if not errors:
                await self.async_set_unique_id(unique_id)
                return self.async_update_reload_and_abort(
                    entry,
                    unique_id=unique_id,
                    data={**entry.data, **data},
                    title=create_title(str(entry.data[CONF_MODEL]), data),
                )
        schema = _reconfigure_schema(transport, str(entry.data[CONF_FAMILY]))
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                schema, user_input if user_input is not None else entry.data
            ),
            errors=errors,
            description_placeholders=placeholders or None,
        )

    def _another_entry_owns(self, unique_id: str, entry: ConfigEntry) -> bool:
        """Whether a different entry already claims this module's identity.

        The helper for uniqueness aborts on the entry being reconfigured as well,
        which would refuse a form submitted without changes.
        """
        return any(
            other.unique_id == unique_id and other.entry_id != entry.entry_id
            for other in self._async_current_entries()
        )

    async def _async_check(self, data: Mapping[str, Any]) -> tuple[dict[str, str], dict[str, str]]:
        """Report why the module could not be reached, if it could not."""
        placeholders = {
            "link": create_link_label(data),
            "address": str(data[CONF_UNIT_ID]),
        }
        error: str | None = None
        extra: dict[str, str] = {}
        try:
            product_id = await async_read_product_id(self.hass, data)
        except ModbusConnectionError as err:
            _LOGGER.debug("cannot open the link %s: %s", create_unique_id(data), err)
            _LOGGER.debug(
                "serial links the modbus component holds: %s",
                ", ".join(held_serial_links(self.hass)) or "none",
            )
            _LOGGER.debug(
                "serial ports used by a YAML modbus setup: %s",
                ", ".join(f"{port} ({name})" for name, port in yaml_hubs_using(self.hass))
                or "none",
            )
            error, extra = self._link_error(data)
        except ModbusExceptionError as err:
            _LOGGER.debug("the device at %s refused the read: %s", create_unique_id(data), err)
            error = "device_refused_read"
        except ModbusError as err:
            _LOGGER.debug("no answer from %s: %s", create_unique_id(data), err)
            error = "cannot_connect"
        except HomeAssistantError as err:
            _LOGGER.debug("the link %s is taken: %s", create_unique_id(data), err)
            error = "connection_conflict"
        else:
            self._product_id = product_id
        if error is None:
            return {}, placeholders
        return {"base": error}, {**placeholders, **extra}

    def _link_error(self, data: Mapping[str, Any]) -> tuple[str, dict[str, str]]:
        """Name what occupies the port when the link could not be opened."""
        hub = yaml_hub_for(self.hass, data)
        if hub is not None:
            return "port_used_by_yaml_hub", {"hub": hub}
        held = same_device_under_another_path(self.hass, data)
        if held is not None:
            _LOGGER.debug("the same device is already open as %s", held)
            return "port_held_elsewhere", {"held": held}
        if not serial_port_exists(data):
            _LOGGER.debug("serial ports present: %s", ", ".join(present_serial_ports()) or "none")
            return "port_missing", {}
        return "cannot_open_link", {}
