import logging
from typing import Any

from jsonpath_ng import parse as jsonpath_parse
from jsonpath_ng.exceptions import JsonPathParserError

logger = logging.getLogger(__name__)


class FeatureExtractor:
    """
    Parses JSONPath expressions from config to extract numeric attributes
    from a raw message dict.

    Args:
        feature_map: Mapping of JSONPath expression -> attribute name.
                     e.g. {"$.cpu": "cpu", "$.ram": "ram"}
        group_by:    JSONPath to get a grouping key per observation,
                     e.g. "$.gateway_id". When set, one observation is
                     produced per unique value found at that path.
    """

    def __init__(
        self,
        feature_map: dict[str, str],
        group_by: str | None = None,
    ) -> None:
        self._feature_map: dict[str, str] = feature_map
        self._group_by: str | None = group_by

        # Pre-compile JSONPath expressions for performance.
        self._compiled: dict[str, Any] = {}
        for path in list(feature_map.keys()) + ([group_by] if group_by else []):
            try:
                self._compiled[path] = jsonpath_parse(path)
            except JsonPathParserError as exc:
                logger.warning("Invalid JSONPath expression %r: %s", path, exc)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def extract(self, raw_message: dict) -> list[tuple[str, dict[str, float]]]:
        """
        Extract observations from a raw message dict.

        Returns a list of (source_id, {attribute: value}) tuples.
        If group_by is configured, one entry is produced per unique value
        found at that path.  Otherwise a single entry with source_id=""
        is returned.
        Returns an empty list when the message cannot be parsed at all.
        """
        if not isinstance(raw_message, dict):
            logger.debug("extract() received non-dict message; skipping.")
            return []

        try:
            # Collect numeric attributes.
            attributes: dict[str, float] = {}
            for path, attr_name in self._feature_map.items():
                value = self._jsonpath_get(path, raw_message)
                if value is None:
                    continue
                try:
                    attributes[attr_name] = float(value)
                except (TypeError, ValueError):
                    logger.debug(
                        "Attribute %r at path %r has non-numeric value %r; skipping.",
                        attr_name,
                        path,
                        value,
                    )

            if not attributes:
                logger.debug("No numeric attributes extracted from message.")
                return []

            # Determine source_id(s).
            if self._group_by:
                group_value = self._jsonpath_get(self._group_by, raw_message)
                if group_value is None:
                    logger.debug(
                        "group_by path %r not found in message; using empty source_id.",
                        self._group_by,
                    )
                    source_id = ""
                else:
                    source_id = str(group_value)
                return [(source_id, attributes)]

            return [("", attributes)]

        except Exception as exc:  # pylint: disable=broad-except
            logger.warning("Unexpected error during extraction: %s", exc, exc_info=True)
            return []

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _jsonpath_get(self, path: str, obj: dict) -> Any:
        """
        Use jsonpath_ng to extract a single value from *obj* at *path*.
        Returns None if the path is not found or the expression is invalid.
        """
        compiled = self._compiled.get(path)
        if compiled is None:
            # Attempt a late compilation (defensive path).
            try:
                compiled = jsonpath_parse(path)
                self._compiled[path] = compiled
            except JsonPathParserError as exc:
                logger.warning("Cannot parse JSONPath %r: %s", path, exc)
                return None

        try:
            matches = compiled.find(obj)
            if matches:
                return matches[0].value
        except Exception as exc:  # pylint: disable=broad-except
            logger.debug("JSONPath evaluation error for %r: %s", path, exc)

        return None
