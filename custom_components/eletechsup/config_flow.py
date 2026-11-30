"""Config flow for Eletechsup.

The interactive steps arrive with the setup work; the class exists so the integration can declare
``config_flow: true`` and pass the manifest checks from the first commit.
"""

from __future__ import annotations

from homeassistant.config_entries import ConfigFlow

from .const import DOMAIN


class EletechsupConfigFlow(ConfigFlow, domain=DOMAIN):
    """Placeholder flow for an Eletechsup device."""

    VERSION = 1
