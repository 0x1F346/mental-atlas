"""Region light (plan v2 sections 3 and 9.5): how much the atlas knows in a life area.

Light is counted from quotes and from nothing else. It never reads a date, a visit or
what the quotes say, so it cannot show wellbeing or attendance (rule 17). A hypothesis
is a guess and not something known, so its quotes are left out.
"""

import math

# Quotes at which a region is fully lit. The first few count most: one quote shows.
FULL_LIGHT = 24


def region_light(quotes: int) -> float:
    """0 for a region with nothing known, rising to 1 at `FULL_LIGHT` quotes."""
    if quotes <= 0:
        return 0.0
    return round(min(1.0, math.sqrt(quotes / FULL_LIGHT)), 2)
