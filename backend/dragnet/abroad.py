"""Does a tip place someone outside the USA? The CIA only gets foreign matters, and a tip from the public can be about one too."""
import re

# Names that are also a US state, a common word, or a person's name are left out: Georgia, Jordan, Chad, Turkey. A miss only means that the CIA isn't told.
COUNTRIES = """Canada|Mexico|Cuba|Bahamas|Jamaica|Panama|Colombia|Venezuela|Brazil|Argentina|Chile|Peru|Iceland|Ireland|United Kingdom|England|Scotland|Wales|France|Spain|Portugal
|Belgium|Netherlands|Holland|Luxembourg|Germany|Switzerland|Austria|Italy|Greece|Malta|Cyprus|Denmark|Norway|Sweden|Finland|Estonia|Latvia|Lithuania|Poland|Czechia|Czech Republic|Slovakia|Hungary
|Romania|Bulgaria|Serbia|Croatia|Slovenia|Albania|Ukraine|Russia|Egypt|Morocco|Tunisia|Nigeria|Ghana|Kenya|Ethiopia|South Africa|Israel|Lebanon|Saudi Arabia|United Arab Emirates|Qatar|Iran|Iraq
|Pakistan|India|Bangladesh|Sri Lanka|Thailand|Vietnam|Cambodia|Malaysia|Singapore|Indonesia|Philippines|China|Taiwan|Japan|South Korea|North Korea|Mongolia|Australia|New Zealand"""
CITIES = """Toronto|Montreal|Vancouver|Calgary|Mexico City|Tijuana|Cancun|Havana|Bogota|Caracas|Sao Paulo|Rio de Janeiro|Buenos Aires|Santiago|Lima|Reykjavik|Dublin|London|Edinburgh|Paris|Marseille|Madrid
|Barcelona|Lisbon|Brussels|Antwerp|Amsterdam|Rotterdam|The Hague|Berlin|Hamburg|Munich|Frankfurt|Zurich|Geneva|Vienna|Rome|Milan|Naples|Venice|Athens|Copenhagen|Oslo|Stockholm|Helsinki|Tallinn|Riga
|Vilnius|Warsaw|Krakow|Prague|Budapest|Bucharest|Sofia|Belgrade|Zagreb|Kyiv|Moscow|Istanbul|Cairo|Casablanca|Marrakesh|Lagos|Accra|Nairobi|Cape Town|Johannesburg|Tel Aviv|Beirut|Dubai|Abu Dhabi|Doha
|Tehran|Baghdad|Karachi|Mumbai|Delhi|Bangkok|Hanoi|Kuala Lumpur|Jakarta|Bali|Manila|Hong Kong|Shanghai|Beijing|Taipei|Tokyo|Osaka|Seoul|Sydney|Melbourne|Auckland"""
_STATE = ("Alabama|Alaska|Arizona|Arkansas|California|Colorado|Connecticut|Delaware|Florida|Georgia|Hawaii|Idaho|Illinois|Indiana|Iowa|Kansas|Kentucky|Louisiana|Maine|Maryland|Massachusetts|Michigan|"
          "Minnesota|Mississippi|Missouri|Montana|Nebraska|Nevada|New|North|South|Ohio|Oklahoma|Oregon|Pennsylvania|Rhode|Tennessee|Texas|Utah|Vermont|Virginia|Washington|West|Wisconsin|Wyoming|[A-Z]{2}\\b")
_one = lambda names: "|".join(n.strip() for n in names.replace("\n", "").split("|"))
_COUNTRY = re.compile(rf"(?<!New )\b(?:{_one(COUNTRIES)})\b")
_CITY = re.compile(rf"\b(?:in|at|near|from|to|outside|around|of)\s+(?:the |central |downtown )?(?:{_one(CITIES)})\b(?!,? (?:{_STATE}))")


def abroad(text: str | None) -> bool:
    return bool(_COUNTRY.search(text or "") or _CITY.search(text or ""))
