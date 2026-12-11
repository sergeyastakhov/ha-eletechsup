"""Ask for the link and the family, then confirm the model the device reports."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any, cast

import probatio
from eletechsup_modbus_library import (
    DeviceFamily,
    DeviceProfile,
    family_for,
    profile_for_product_id,
    profiles_for_family,
    require_profile,
)
from homeassistant.config_entries import (
    SOURCE_USER,
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_DEVICE, CONF_HOST, CONF_PORT
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.selector import (
    BooleanSelector,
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
    CONF_CONFIRM,
    CONF_FAMILY,
    CONF_MODEL,
    CONF_PARITY,
    CONF_STOPBITS,
    CONF_TYPE,
    CONF_UNIT_ID,
    CONF_VARIANT,
    DEFAULT_BAUDRATE,
    DEFAULT_PARITY,
    DEFAULT_UNIT_ID,
    DOMAIN,
    OPTION_BY_PARITY,
    PARITY_BY_OPTION,
    STOPBIT_OPTIONS,
    SUPPORTED_FAMILIES,
    TYPE_SERIAL,
    TYPE_TCP,
)
from .helpers import (
    async_check_family,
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

    from eletechsup_modbus_library import EletechsupDevice

    from .coordinator import EletechsupCoordinator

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
            options=list(SUPPORTED_FAMILIES),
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
            # The front end preselects the first option of a dropdown; an explicit
            # empty default keeps the field blank until a family is chosen, and the
            # selector rejects that empty value like any value outside the list.
            probatio.Required(CONF_FAMILY, default=""): _family_selector(),
            # The serial port is the common case; the spec promises it is proposed.
            probatio.Required(CONF_TYPE, default=TYPE_SERIAL): _type_selector(),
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
        if family.parity_codes:
            fields[probatio.Required(CONF_PARITY, default=transport.defaults[CONF_PARITY])] = (
                _select(list(family.parity_codes))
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


def _model_schema(
    family: str,
    default_model: str | None,
    variants: tuple[str, ...],
    *,
    include_model: bool,
) -> Schema:
    """The model step, built only from fields that have an alternative.

    Each documented measurement range is a profile of its own, so the range is
    picked as a model. A field is present only when there is something to choose:
    one model or one variant is applied automatically, so asking for it would be
    a confirmation, not a choice.
    """
    fields: dict[Any, Any] = {}
    if include_model:
        models = [profile.model for profile in profiles_for_family(family)]
        marker = probatio.Required(CONF_MODEL, default=default_model or "")
        fields[marker] = _select(models)
    if len(variants) > 1:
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
        self._product_id: int | None = None
        self._proposed_profile: DeviceProfile | None = None
        self._model_chosen = False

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
            if not family_for(self._family).parity_codes:
                # The family has no parity register: the link is fixed 8N1. The
                # entry still carries the value, because the port parameters and
                # the unique id are built from it.
                data.setdefault(CONF_PARITY, DEFAULT_PARITY)
            unique_id = create_unique_id(data)
            self._abort_stale_flows(unique_id)
            await self.async_set_unique_id(unique_id)
            self._abort_if_unique_id_configured()
            errors, placeholders = await self._async_check(data)
            if not errors:
                self._link = data
                family = family_for(self._family)
                models = profiles_for_family(self._family)
                if family.has_product_id:
                    product_id = self._product_id
                    assert product_id is not None  # noqa: S101 - set by a successful check
                    self._proposed_profile = profile_for_product_id(data[CONF_FAMILY], product_id)
                else:
                    self._proposed_profile = models[0] if len(models) == 1 else None
                if self._proposed_profile is None and len(models) == 1:
                    self._proposed_profile = models[0]
                if (
                    len(models) == 1
                    and self._proposed_profile is not None
                    and len(self._proposed_profile.variants) <= 1
                ):
                    return self._create_entry(self._proposed_profile)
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
        """Confirm the remaining choices of the family."""
        if user_input is None:
            return self._show_model_form()
        models = profiles_for_family(str(self._link[CONF_FAMILY]))
        chosen: DeviceProfile
        if not self._model_chosen and len(models) > 1:
            chosen = require_profile(user_input[CONF_MODEL])
            self._proposed_profile = chosen
            self._model_chosen = True
        else:
            proposed = self._proposed_profile
            assert proposed is not None  # noqa: S101 - set by the previous step
            chosen = proposed
        if len(chosen.variants) > 1 and CONF_VARIANT not in user_input:
            return self._show_model_form()
        data = {**self._link, CONF_MODEL: chosen.model}
        if chosen.variants:
            data[CONF_VARIANT] = user_input[CONF_VARIANT]
        return self._create_entry(chosen, data)

    async def async_step_model_by_marking(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """The same step for a family without a Product ID register."""
        return await self.async_step_model(user_input)

    def _abort_stale_flows(self, unique_id: str) -> None:
        """Drop an unfinished flow for the same device left in the manager.

        A flow survives a browser reload. When the retry submits the same link,
        ``async_set_unique_id`` would find that flow and abort the new one with
        ``already_in_progress``, leaving no way to continue without a restart.
        """
        for progress in self.hass.config_entries.flow.async_progress_by_handler(
            self.handler, include_uninitialized=True
        ):
            if progress["flow_id"] == self.flow_id:
                continue
            if progress["context"].get("source") != SOURCE_USER:
                continue
            if progress["context"].get("unique_id") == unique_id:
                self.hass.config_entries.flow.async_abort(progress["flow_id"])

    def _create_entry(
        self,
        profile: DeviceProfile,
        data: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Create the entry for a model whose choices are already known."""
        entry_data = {**self._link, CONF_MODEL: profile.model, **(data or {})}
        if profile.variants and CONF_VARIANT not in entry_data and len(profile.variants) == 1:
            entry_data[CONF_VARIANT] = profile.variants[0]
        return self.async_create_entry(
            title=create_title(profile.model, entry_data),
            data=entry_data,
        )

    def _show_model_form(self) -> ConfigFlowResult:
        """Ask only for the choices that are still open."""
        proposed = self._proposed_profile
        family = str(self._link[CONF_FAMILY])
        models = profiles_for_family(family)
        include_model = len(models) > 1 and not self._model_chosen
        step_id = "model" if family_for(family).has_product_id else "model_by_marking"
        return self.async_show_form(
            step_id=step_id,
            data_schema=_model_schema(
                family,
                proposed.model if proposed is not None else None,
                () if include_model or proposed is None else proposed.variants,
                include_model=include_model,
            ),
            description_placeholders={
                "product_id": "—" if self._product_id is None else str(self._product_id)
            },
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the link settings or the bus address of an existing entry."""
        entry: ConfigEntry = self._get_reconfigure_entry()
        self._family = str(entry.data[CONF_FAMILY])
        transport = TRANSPORTS[entry.data[CONF_TYPE]]
        errors: dict[str, str] = {}
        placeholders: dict[str, str] = {}
        if user_input is not None:
            data = {CONF_TYPE: transport.key, **user_input}
            if not family_for(self._family).parity_codes:
                data.setdefault(CONF_PARITY, entry.data.get(CONF_PARITY, DEFAULT_PARITY))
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
        family = family_for(str(data.get(CONF_FAMILY, self._family)))
        try:
            if family.has_product_id:
                self._product_id = await async_read_product_id(self.hass, data)
            else:
                await async_check_family(self.hass, data, family)
                self._product_id = None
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
            if family.has_product_id:
                error = "device_refused_read"
            else:
                error = "device_refused_check"
                register = "unknown" if err.block is None else f"0x{err.block.address:04X}"
                extra = {"register": register}
        except ModbusError as err:
            _LOGGER.debug("no answer from %s: %s", create_unique_id(data), err)
            error = "cannot_connect"
        except HomeAssistantError as err:
            _LOGGER.debug("the link %s is taken: %s", create_unique_id(data), err)
            error = "connection_conflict"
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

    @staticmethod
    def async_get_options_flow(config_entry: ConfigEntry) -> EletechsupOptionsFlow:  # noqa: ARG004
        """Offer the dialog that writes the bus settings."""
        return EletechsupOptionsFlow()


def _bus_settings_schema(family: DeviceFamily) -> Schema:
    """The values that decide how the module answers on the bus."""
    fields: dict[Any, Any] = {}
    if family.baudrate_writable:
        fields[probatio.Required(CONF_BAUDRATE)] = probatio.All(
            probatio.Coerce(str),
            _select([str(rate) for rate in family.baudrates]),
            probatio.Coerce(int),
        )
    if family.parity_codes:
        fields[probatio.Required(CONF_PARITY)] = _select(list(family.parity_codes))
    if family.address_writable:
        fields[probatio.Required(CONF_UNIT_ID)] = _number(family.min_address, family.max_address)
    return Schema(fields)


CONFIRM_SCHEMA = Schema({probatio.Required(CONF_CONFIRM, default=False): BooleanSelector()})


class EletechsupOptionsFlow(OptionsFlow):
    """Change the bus settings, where the warning can be shown before the write.

    The module may apply the address immediately while speed and parity need a
    power cycle. The dialog warns about the fields the user actually changed and
    writes nothing without a second confirmation. The entry keeps its own link
    values: reloading it would break a link that still works.
    """

    def __init__(self) -> None:
        """Start with nothing to write."""
        super().__init__()
        self._new_values: dict[str, Any] = {}

    @property
    def _coordinator(self) -> EletechsupCoordinator:
        """The runtime object of the entry this dialog belongs to."""
        return cast("EletechsupCoordinator", self.config_entry.runtime_data)

    @property
    def _device(self) -> EletechsupDevice:
        """The object that reads and writes the module."""
        return self._coordinator.device

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for the bus values the profile allows to write."""
        device = self._device
        family = device.profile.family
        if user_input is not None:
            values: dict[str, Any] = {}
            if family.baudrate_writable:
                values[CONF_BAUDRATE] = int(user_input[CONF_BAUDRATE])
            if family.parity_codes:
                values[CONF_PARITY] = str(user_input[CONF_PARITY])
            if family.address_writable:
                values[CONF_UNIT_ID] = int(user_input[CONF_UNIT_ID])
            if self._unchanged(values, device):
                return self.async_create_entry(data={})
            self._new_values = values
            return await self._async_confirm(self._confirm_step(values, device), None)
        parity = device.parity
        suggested: dict[str, Any] = {}
        if family.baudrate_writable:
            suggested[CONF_BAUDRATE] = str(device.baudrate or DEFAULT_BAUDRATE)
        if family.parity_codes:
            suggested[CONF_PARITY] = DEFAULT_PARITY if parity is None else OPTION_BY_PARITY[parity]
        if family.address_writable:
            address = device.settings_snapshot.address
            suggested[CONF_UNIT_ID] = address or DEFAULT_UNIT_ID
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                _bus_settings_schema(family), suggested
            ),
        )

    async def async_step_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm a change that takes effect after a power cycle."""
        return await self._async_confirm("confirm", user_input)

    async def async_step_confirm_immediate(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm a change that takes effect at once."""
        return await self._async_confirm("confirm_immediate", user_input)

    async def async_step_confirm_mixed(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm a change where one value is immediate and another needs a restart."""
        return await self._async_confirm("confirm_mixed", user_input)

    async def _async_confirm(
        self, step_id: str, user_input: dict[str, Any] | None
    ) -> ConfigFlowResult:
        """Show or process the confirmation of one write."""
        if user_input is not None:
            if not user_input.get(CONF_CONFIRM):
                return self.async_create_entry(data={})
            try:
                await self._coordinator.async_write_link_settings(
                    baudrate=self._new_values.get(CONF_BAUDRATE),
                    parity=(
                        PARITY_BY_OPTION[self._new_values[CONF_PARITY]]
                        if CONF_PARITY in self._new_values
                        else None
                    ),
                    address=self._new_values.get(CONF_UNIT_ID),
                )
            except HomeAssistantError as err:
                return self.async_show_form(
                    step_id=step_id,
                    data_schema=CONFIRM_SCHEMA,
                    errors={"base": err.translation_key or "cannot_write"},
                )
            return self.async_create_entry(data={})
        return self.async_show_form(step_id=step_id, data_schema=CONFIRM_SCHEMA)

    def _confirm_step(self, values: dict[str, Any], device: EletechsupDevice) -> str:
        """Choose the warning that matches the fields the user changed."""
        family = device.profile.family
        address_changed = (
            values.get(CONF_UNIT_ID) is not None
            and values[CONF_UNIT_ID] != device.settings_snapshot.address
        )
        baudrate_changed = (
            values.get(CONF_BAUDRATE) is not None and values[CONF_BAUDRATE] != device.baudrate
        )
        parity_changed = values.get(CONF_PARITY) is not None and (
            device.parity is None or values[CONF_PARITY] != OPTION_BY_PARITY[device.parity]
        )
        link_changed = baudrate_changed or parity_changed
        immediate = (address_changed and family.address_applies_immediately) or (
            link_changed and not family.bus_settings_need_power_cycle
        )
        restart = (address_changed and not family.address_applies_immediately) or (
            link_changed and family.bus_settings_need_power_cycle
        )
        if immediate and restart:
            return "confirm_mixed"
        if immediate:
            return "confirm_immediate"
        return "confirm"

    def _unchanged(self, values: dict[str, Any], device: EletechsupDevice) -> bool:
        """Whether the module already stores exactly these values."""
        baudrate = values.get(CONF_BAUDRATE)
        if baudrate is not None and baudrate != device.baudrate:
            return False
        option = values.get(CONF_PARITY)
        if option is not None:
            parity = device.parity
            if parity is None or option != OPTION_BY_PARITY[parity]:
                return False
        address = values.get(CONF_UNIT_ID)
        return address is None or address == device.settings_snapshot.address
