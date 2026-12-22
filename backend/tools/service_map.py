TMDB_TO_WATCHMODE_NAME: dict[str, str] = {
    "Netflix": "Netflix",
    "Amazon Prime Video": "Prime Video",
    "Apple TV": "AppleTV+",
    "Apple TV Amazon Channel": "AppleTV+ Amazon Channel",
    "Disney Plus": "Disney+",
    "Crunchyroll": "Crunchyroll Premium",
    "Paramount Plus": "Paramount+",
    "Tubi TV": "Tubi TV",
    "Sky Go": "Sky Go",
    "BBC iPlayer": "BBC iPlayer",
    "MUBI": "MUBI",
    "Amazon Prime Video Free with Ads": "Prime Video Free with Ads",
    "BFI Player": "BFI Player",
    "ITVX": "ITVX",
    "YouTube": "YouTube",
    "Shudder": "Shudder",
    "Arrow Video Amazon Channel": "Arrow Video Amazon Channel",
    "GuideDoc": "GuideDoc",
    "YouTube Premium": "Youtube Premium",
    "Hayu Amazon Channel": "Hayu (Via Amazon Prime)",
    "Curiosity Stream": "Curiosity Stream",
    "Flix Premiere": "Flix Premiere",
    "Now TV": "Now TV",
    "WOW Presents Plus": "WOW Presents Plus",
    "Acorn TV": "Acorn TV",
    "AcornTV Amazon Channel": "Acorn TV (via Amazon Prime)",
    "CuriosityStream Amazon Channel": "Curiosity Stream (Via Amazon Prime)",
    "Discovery+ Amazon Channel": "Discovery+ (Via Amazon Prime)",
    "Fandor Amazon Channel": "Fandor (Via Amazon Prime)",
    "Shout! Factory Amazon Channel": "Shout! Factory TV (Via Amazon Prime)",
    "Shudder Amazon Channel": "Shudder (Via Amazon Prime)",
    "Pluto TV": "Pluto TV",
    "Paramount+ Amazon Channel": "Paramount+ (Via Amazon Prime)",
    "Discovery+": "Discovery+",
    "MGM Plus Amazon Channel": "MGM+ (Via Amazon Prime)",
    "ITVX Premium": "ITVX Premium",
    "Kocowa": "Kocowa",
    "Lionsgate+ Amazon Channels": "Lionsgate+ (Via Amazon Prime)",
    "HBO Max": "HBO Max",
}

# Watchmode lists ITVX in its source catalogue, but its per-title results call
# the same service "ITV Player".
_WATCHMODE_ALIASES: dict[str, list[str]] = {"ITVX": ["ITV Player"]}


def to_watchmode_names(tmdb_names: list[str]) -> list[str]:
    """Every Watchmode source name that counts as one of these TMDB providers."""
    names = [TMDB_TO_WATCHMODE_NAME[n] for n in tmdb_names if n in TMDB_TO_WATCHMODE_NAME]
    return names + [alias for n in names for alias in _WATCHMODE_ALIASES.get(n, [])]
