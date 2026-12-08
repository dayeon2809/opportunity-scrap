import re

GENRES = {
    "dance": ("무용", "Dance", r"danc(?:e|ers|ing)|choreograph\w*|danse|tanz|舞踊|舞蹈|무용"),
    "theatre": ("연극", "Theatre", r"theat(?:re|er)|drama|dramaturg\w*|théâtre|演劇|戲劇|연극"),
    "circus": ("서커스", "Circus", r"circus|cirque|circo|서커스"),
    "music": ("음악", "Music", r"music(?:ians?)?|musique|musik|音楽|音樂|음악"),
    "traditional_arts": ("전통예술", "Traditional arts", r"traditional arts?|folk arts?|traditionelle kunst|伝統芸能|전통예술"),
    "musical_theatre": ("뮤지컬", "Musical theatre", r"musicals?|music theat(?:re|er)|ミュージカル|뮤지컬"),
    "performance": ("퍼포먼스", "Performance", r"performance art|performing arts|performers|ライブアート|表演藝術|퍼포먼스"),
    "visual_arts": ("시각예술", "Visual arts", r"visual arts?|visual artists?|arts visuels|bildende kunst|美術|視覺藝術|시각예술"),
    "media_arts": ("미디어아트", "Media arts", r"media arts?|digital arts?|medienkunst|arts numériques|メディアアート|新媒體藝術|미디어아트"),
    "interactive_art": ("인터랙티브 아트", "Interactive art", r"interactive arts?|interaktive kunst|互動藝術|인터랙티브 아트"),
    "ai_art": ("AI Art", "AI art", r"ai art|ai-generated art|artificial intelligence (?:and|in) art|kunst und ki|人工知能アート|AI藝術"),
    "xr": ("XR / VR / AR", "XR / VR / AR", r"\bXR\b|\bVR\b|virtual reality|augmented reality|mixed reality|擴增實境|가상현실"),
    "sound_art": ("사운드아트", "Sound art", r"sound arts?|sound artists?|klangkunst|サウンドアート|聲音藝術|사운드아트"),
    "multidisciplinary": ("다원예술", "Multidisciplinary arts", r"multi[- ]?disciplinary|cross[- ]disciplinary arts|複合芸術|다원예술"),
    "interdisciplinary": ("융복합예술", "Interdisciplinary arts", r"inter[- ]?disciplinary|transdisciplinary|cross[- ]media art|跨領域|융복합예술"),
    "art_technology": ("예술기술", "Art and technology", r"art and technology|art technology|creative technolog\w*|kunst und technik|藝術科技|예술기술"),
    "community_art": ("커뮤니티 아트", "Community art", r"community arts?|participatory arts?|socially engaged art|社區藝術|커뮤니티 아트"),
    "arts_research": ("예술연구", "Arts research", r"art(?:istic|s) research|practice[- ]based research|recherche artistique|芸術研究|예술연구"),
    "arts_producing": ("예술기획 및 프로듀싱", "Arts producing and programming", r"arts produc(?:ing|ers?)|arts programming|curat(?:or|ing|orial)|藝術策劃|예술기획"),
}
TYPES = {
    "festival_call": (0, r"festival.{0,24}(?:open call|call for)|open call.{0,26}festival|festival de artes"),
    "performance_call": (0, r"performance call|performance proposals|call for (?:works|performance|performing artists)|公演作品募集"),
    "touring": (0, r"touring (?:opportunity|programme|program)|tour (?:invitation|funding)|diffusion internationale"),
    "coproduction": (0, r"co[- ]?production|joint production|koproduktion|共同制作|coproducción"),
    "showcase": (0, r"showcas(?:e|ing)|plateforme de présentation"),
    "market": (0, r"performing arts market|arts marketplace|pitch new works|marché des arts"),
    "travel_support": (0, r"travel grants?|mobility grants?|travel bursar\w*|mobilitätsförderung"),
    "grant": (0, r"\bgrants?\b|subvention|förderung|助成金|補助金|funding"),
    "residency": (1, r"residen(?:cy|cies|ce|t programme)|residenz|résidence|residencia|artist.in.residence|レジデンス|駐村"),
    "creator_support": (1, r"choreograph\w* (?:award|fund|grant)|artist development|creative development"),
    "exchange": (1, r"international (?:cultural |arts? )?exchange|cultural exchange|intercambio|國際交流"),
    "media_call": (1, r"media arts?|projection mapping|creative technology"),
    "exhibition": (1, r"exhibition|exposition|ausstellung|exposición|展覧会|展覽"),
    "fellowship": (1, r"fellowship|boursier|stipendium"),
    "award": (1, r"\b(?:prize|award|competition|contest|preis|concours|premio)\b"),
    "workshop": (2, r"workshop|atelier pratique|ワークショップ"),
    "education": (2, r"training|summer school|masterclass|education|formation"),
    "conference": (2, r"conference|symposium|symposiums|colloque|konferenz"),
    "hackathon": (2, r"hackathon|hack day"),
    "job": (2, r"\bjobs?\b|vacancy|recruitment|internship|stellenangebot|採用"),
    "networking": (2, r"networking|peer network|meet[- ]?up"),
    "other": (2, r"(?!)"),
}
LEGACY_GENRES = {
    "dance": "dance", "theatre": "theatre_musical", "music": "music", "traditional_arts": "traditional",
    "musical_theatre": "theatre_musical", "visual_arts": "visual", "multidisciplinary": "interdisciplinary",
    "interdisciplinary": "interdisciplinary", "arts_producing": "culture_planning",
}


def genres_for(text):
    tags = {}
    for genre, (ko, en, pattern) in GENRES.items():
        if match := re.search(pattern, text, re.I):
            tags[genre] = {"code": genre, "ko": ko, "en": en, "original": match.group()}
    return tags


def opportunity_type(title, text, default=None):
    for content in (title, text[:900]):
        candidates = [(key, level) for key, (level, pattern) in TYPES.items() if re.search(pattern, content, re.I)]
        if content == title and candidates:
            return min(candidates, key=lambda pair: pair[1])[0]
        if default:
            return default
        if candidates:
            return min(candidates, key=lambda pair: pair[1])[0]
    return "other"
