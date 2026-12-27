"""feeding.py: the rules that turn a GloBI answer into an eating link, shared by the place builder (jobs/autogen.py) and regenerate (jobs/regenerate.py)."""
RAPTOR = {'Accipitriformes', 'Strigiformes', 'Falconiformes', 'Cathartiformes'}
CETACEAN = {'Phocoenidae', 'Delphinidae', 'Balaenidae', 'Balaenopteridae', 'Eschrichtiidae', 'Ziphiidae', 'Physeteridae', 'Kogiidae', 'Monodontidae', 'Platanistidae', 'Iniidae', 'Pontoporiidae', 'Lipotidae', 'Neobalaenidae'}
CARNIVORE_ONLY = {'Odonata', 'Scorpiones'}
MAX_EATERS = 8   # a food keeps at most this many eaters, unless it is an eater's only food


def plausible(c, s):
    """Eater c, food s (dicts with g, order, family, latin): False for records that are biologically implausible (size or diet)."""
    if s['g'] == 'Plants' and (c.get('order') == 'Cetacea' or c.get('family') in CETACEAN): return False   # a whale, dolphin or porpoise does not eat a land plant (#1410; Ebey's Landing, 11 Dec)
    if s['g'] == 'Plants' and c.get('order') in CARNIVORE_ONLY: return False   # a dragonfly or a scorpion eats no plant; GloBI records of it sitting on one are not feeding (#1599)
    if c['latin'].split()[0] in ('Nerodia', 'Thamnophis') and s['g'] in ('Mammals', 'Birds'): return False
    if s['g'] in ('Mammals', 'Birds') and c['g'] == 'Birds' and c.get('order') not in RAPTOR: return False
    if s['g'] in ('Mammals', 'Birds') and c['g'] == 'Mammals' and c.get('order') not in ('Carnivora', 'Didelphimorphia', 'Soricomorpha', 'Eulipotyphla'): return False
    if s['g'] == 'Mammals' and c['g'] in ('Amphibians', 'Fish', 'Insects'): return False
    return True


def level(food, eaten):
    """The evidence code when the GloBI names `eaten` (lower case) cover `food`: g the species, gg a plant's genus, gf a plant's family; None otherwise."""
    if food['latin'].lower() in eaten: return 'g'
    if food['g'] != 'Plants': return None
    if food.get('genus') and food['genus'].lower() in eaten: return 'gg'
    if food.get('family') and food['family'].lower() in eaten: return 'gf'
    return None
