import math
from datetime import datetime, timedelta
from sgp4.api import Satrec, jday


class OrbitalGeometry:
    EARTH_RADIUS_KM = 6378.137

    @staticmethod
    def _datetime_to_jd(time_utc: datetime) -> tuple[float, float]:
        return jday(
            time_utc.year,
            time_utc.month,
            time_utc.day,
            time_utc.hour,
            time_utc.minute,
            time_utc.second + time_utc.microsecond / 1e6,
        )

    @staticmethod
    def _gmst_degrees(jd: float, fr: float) -> float:
        ut1_jd = (jd + fr) - 2451545.0
        gmst = 280.46061837 + 360.98564736629 * ut1_jd
        return gmst % 360.0

    @classmethod
    def _station_eci_km(cls, station_lat: float, station_lon: float, jd: float, fr: float) -> tuple[float, float, float]:
        lat_rad = math.radians(station_lat)
        lon_rad = math.radians(station_lon)
        gmst_rad = math.radians(cls._gmst_degrees(jd, fr))
        lst_rad = lon_rad + gmst_rad

        cos_lat = math.cos(lat_rad)
        sin_lat = math.sin(lat_rad)

        x = cls.EARTH_RADIUS_KM * cos_lat * math.cos(lst_rad)
        y = cls.EARTH_RADIUS_KM * cos_lat * math.sin(lst_rad)
        z = cls.EARTH_RADIUS_KM * sin_lat
        return x, y, z

    @classmethod
    def calculate_elevation(
        cls,
        satrec: Satrec,
        time_utc: datetime,
        station_lat: float,
        station_lon: float,
    ) -> float:
        jd, fr = cls._datetime_to_jd(time_utc)
        error, sat_eci, _ = satrec.sgp4(jd, fr)
        if error != 0:
            return -999.0

        sx, sy, sz = sat_eci
        gx, gy, gz = cls._station_eci_km(station_lat, station_lon, jd, fr)

        # Vettore topocentrico dalla stazione al satellite
        rx = sx - gx
        ry = sy - gy
        rz = sz - gz
        slant_range = math.sqrt(rx * rx + ry * ry + rz * rz)
        if slant_range == 0.0:
            return 90.0

        # Versore verticale locale (dalla stazione verso l'esterno)
        g_norm = math.sqrt(gx * gx + gy * gy + gz * gz)
        ux = gx / g_norm
        uy = gy / g_norm
        uz = gz / g_norm

        # Prodotto scalare tra direzione verso il satellite e verticale locale
        dot_product = (rx * ux + ry * uy + rz * uz) / slant_range
        dot_product = max(-1.0, min(1.0, dot_product))

        elevation_deg = math.degrees(math.asin(dot_product))
        return elevation_deg

    @classmethod
    def _refine_boundary(
        cls,
        satrec: Satrec,
        t_inside: datetime,
        t_outside: datetime,
        station_lat: float,
        station_lon: float,
        min_elevation: float,
        iterations: int = 8,
    ) -> datetime:
        low = t_inside
        high = t_outside
        for _ in range(iterations):
            mid = low + (high - low) / 2
            elev = cls.calculate_elevation(satrec, mid, station_lat, station_lon)
            if elev >= min_elevation:
                low = mid
            else:
                high = mid
        return low

    @classmethod
    def find_passes(
        cls,
        satrec: Satrec,
        start_scan: datetime,
        end_scan: datetime,
        station_lat: float,
        station_lon: float,
        min_elevation: float = 0.0,
        step: timedelta = timedelta(minutes=1),
    ) -> list[tuple[datetime, datetime]]:
        if end_scan <= start_scan:
            return []

        passes: list[tuple[datetime, datetime]] = []
        current_time = start_scan
        prev_time: datetime | None = None
        prev_visible = False
        pass_start: datetime | None = None

        while current_time <= end_scan:
            elev = cls.calculate_elevation(satrec, current_time, station_lat, station_lon)
            is_visible = elev >= min_elevation

            if is_visible and not prev_visible:
                if prev_time is not None:
                    pass_start = cls._refine_boundary(
                        satrec,
                        t_inside=current_time,
                        t_outside=prev_time,
                        station_lat=station_lat,
                        station_lon=station_lon,
                        min_elevation=min_elevation,
                    )
                else:
                    pass_start = current_time
            elif not is_visible and prev_visible and pass_start is not None:
                if prev_time is not None:
                    pass_end = cls._refine_boundary(
                        satrec,
                        t_inside=prev_time,
                        t_outside=current_time,
                        station_lat=station_lat,
                        station_lon=station_lon,
                        min_elevation=min_elevation,
                    )
                else:
                    pass_end = current_time
                if pass_end > pass_start:
                    passes.append((pass_start, pass_end))
                pass_start = None

            prev_time = current_time
            prev_visible = is_visible
            current_time += step

        if prev_visible and pass_start is not None and end_scan > pass_start:
            passes.append((pass_start, end_scan))

        return passes