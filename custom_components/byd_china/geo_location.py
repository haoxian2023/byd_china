"""Map markers for the charging and fuel stations around the vehicle.

Every station that the nearby coordinator keeps (after the radius and
fast-charger filters) is published as a ``geo_location`` entity so it shows up
on any Home Assistant map card that lists the matching ``source``.

``GeolocationEvent`` fixes both ``state`` (the distance) and
``state_attributes``, so the station name, price and idle connectors are packed
into the entity name, which is what the map displays.
"""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.geo_location import GeolocationEvent
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import BydNearbyUpdateCoordinator, NearbySnapshot

_LOGGER = logging.getLogger(__name__)

SOURCE_CHARGE = "byd_china_charge"
SOURCE_FUEL = "byd_china_fuel"

#: AC/DC counters are the authoritative idle figure; the per-standard counters
#: are only used when the former are missing.
_IDLE_PRIMARY = ("acIdleConnectorCount", "dcIdleConnectorCount")
_IDLE_SECONDARY = (
    "fastIdleChargeConnectorNum",
    "superIdleChargeConnectorNum",
    "flashIdleChargeConnectorNum",
    "slowIdleChargeConnectorNum",
)


def _number(station: dict[str, Any], key: str) -> float:
    """Read a numeric field, tolerating strings and missing values."""
    try:
        return float(station.get(key) or 0)
    except (TypeError, ValueError):
        return 0.0


def _idle_connectors(station: dict[str, Any]) -> int:
    """Number of free connectors, using the most reliable counter available."""
    primary = sum(_number(station, key) for key in _IDLE_PRIMARY)
    if primary:
        return int(primary)
    return int(sum(_number(station, key) for key in _IDLE_SECONDARY))


def _charge_price(station: dict[str, Any]) -> float:
    """Electricity fee plus service fee, in CNY per kWh."""
    return _number(station, "currentPeriodElectricityFee") + _number(
        station, "currentPeriodServiceFee"
    )


def _fuel_price(station: dict[str, Any]) -> float | None:
    """Channel price of 92# petrol, in CNY per litre."""
    for price in station.get("stationPricesList") or []:
        code = str(price.get("oilCode") or price.get("oilName") or "")
        if code.startswith("92"):
            try:
                return float(price.get("channelPrice"))
            except (TypeError, ValueError):
                return None
    return None


def _label(kind: str, station: dict[str, Any]) -> str:
    """Build the text the map shows for this station."""
    if kind == "charge":
        name = station.get("stationName") or "充电站"
        return (
            f"{name} · ¥{_charge_price(station):.2f}/度 "
            f"· 空闲{_idle_connectors(station)}"
        )
    name = station.get("oilStationName") or "加油站"
    price = _fuel_price(station)
    if price is None:
        return name
    return f"{name} · 92# ¥{price:.2f}"


def _coordinates(station: dict[str, Any]) -> tuple[float | None, float | None]:
    """Return the station position (the charging and fuel APIs differ)."""
    latitude = station.get("stationLat") or station.get("gdStationLat")
    longitude = station.get("stationLng") or station.get("gdStationLng")
    try:
        return float(latitude), float(longitude)
    except (TypeError, ValueError):
        return None, None


def _station_key(kind: str, station: dict[str, Any]) -> str:
    """Stable identifier used to match a station across refreshes."""
    if kind == "charge":
        raw = station.get("id") or station.get("operatorStationId")
    else:
        raw = station.get("oilStationId") or station.get("stationId")
    return f"{kind}_{raw}"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Create one marker manager per vehicle."""
    data = hass.data[DOMAIN][entry.entry_id]
    for vin, coordinator in data.get("nearby_coordinators", {}).items():
        manager = _StationMarkerManager(hass, coordinator, vin, async_add_entities)
        manager.async_start()
        entry.async_on_unload(manager.async_stop)


class _StationMarkerManager:
    """Keep the set of geo_location entities in sync with the coordinator."""

    def __init__(
        self,
        hass: HomeAssistant,
        coordinator: BydNearbyUpdateCoordinator,
        vin: str,
        add_entities: AddEntitiesCallback,
    ) -> None:
        self.hass = hass
        self.coordinator = coordinator
        self.vin = vin
        self.add_entities = add_entities
        self.markers: dict[str, BydStationMarker] = {}
        self._unsub: Any = None

    @callback
    def async_start(self) -> None:
        """Subscribe to the coordinator and publish the first batch."""
        self._unsub = self.coordinator.async_add_listener(self._async_sync)
        self._async_sync()

    @callback
    def async_stop(self) -> None:
        """Drop the subscription when the entry unloads."""
        if self._unsub is not None:
            self._unsub()
            self._unsub = None

    @callback
    def _async_sync(self) -> None:
        """Add new stations, update the known ones, remove the vanished ones."""
        snapshot: NearbySnapshot | None = self.coordinator.data
        if snapshot is None:
            return

        wanted: dict[str, tuple[str, dict[str, Any]]] = {}
        for kind, stations in (("charge", snapshot.charging), ("fuel", snapshot.fuel)):
            for station in stations:
                wanted[_station_key(kind, station)] = (kind, station)

        for key in list(self.markers):
            if key not in wanted:
                marker = self.markers.pop(key)
                self.hass.async_create_task(marker.async_remove(force_remove=True))

        new_markers: list[BydStationMarker] = []
        for key, (kind, station) in wanted.items():
            marker = self.markers.get(key)
            if marker is None:
                marker = BydStationMarker(self.vin, kind, key, station)
                self.markers[key] = marker
                new_markers.append(marker)
            else:
                marker.async_update_station(station)
                marker.async_write_ha_state()

        if new_markers:
            self.add_entities(new_markers)


class BydStationMarker(GeolocationEvent):
    """A charging or fuel station plotted on the map."""

    _attr_should_poll = False
    _attr_has_entity_name = False

    def __init__(
        self,
        vin: str,
        kind: str,
        key: str,
        station: dict[str, Any],
    ) -> None:
        self._vin = vin
        self._kind = kind
        self._key = key
        self.entity_id = f"geo_location.byd_{key.lower()}"
        self._attr_unique_id = f"{vin}_geo_{key}"
        self._attr_source = SOURCE_CHARGE if kind == "charge" else SOURCE_FUEL
        self._attr_icon = "mdi:ev-station" if kind == "charge" else "mdi:gas-station"
        self.async_update_station(station)

    @callback
    def async_update_station(self, station: dict[str, Any]) -> None:
        """Refresh name, position and distance from a station record."""
        self._attr_name = _label(self._kind, station)
        latitude, longitude = _coordinates(station)
        self._attr_latitude = latitude
        self._attr_longitude = longitude
        self._attr_distance = _number(station, "distance") or None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Expose the raw station key so templates can match the sensor data."""
        return {"byd_station": self._key, "byd_kind": self._kind}
