"""The trophic level of an animal, from what its own sources say (owner 8 Dec: the level belongs to the species writer, `jobs/addspecies.py`, not to `regenerate`).

level(text, tax) -> (tl, why). `text` is the species' Wikipedia intro, `tax` its GBIF record. Only clear cases get a level; anything else returns (None, why) and the species is refused until a person sets the level. Why not from the links of a place: the links found for a species are only the ones a record exists for, so 'only plant links' does not make an animal a plant eater (a shrew was given 2 that way)."""
import re

CARN = re.compile(r'\b(carnivor\w*|predator\w*|insectivor\w*|piscivor\w*|feeds? (?:mainly |mostly |primarily )?on (?:insects|fish|small mammals|birds|rodents|reptiles|prey)|preys? on)\b', re.I)
APEX = re.compile(r'\b(apex predator|top predator|largest (?:land )?carnivor\w*)\b', re.I)
OMNI = re.compile(r'\bomnivor\w*\b', re.I)
HERB = re.compile(r'\b(herbivor\w*|folivor\w*|frugivor\w*|granivor\w*|nectarivor\w*|graminivor\w*|grazers?|browsers?|feeds? (?:mainly |mostly |primarily )?on (?:leaves|seeds|fruits?|nectar|grass(?:es)?|plants|foliage))\b', re.I)
# Orders whose members are plant eaters as a rule (the master list treats them as level 2)
HERB_ORDERS = {'Psittaciformes', 'Lepidoptera', 'Orthoptera', 'Columbiformes', 'Lagomorpha', 'Rodentia', 'Proboscidea', 'Diprotodontia', 'Hyracoidea', 'Sirenia', 'Artiodactyla', 'Perissodactyla'}


# An omnivore's level follows its group (the convention of the master list: primates, fruit bats, boars and Peromyscus are 2; raccoons, foxes and ravens are 3). A group not listed is left to a person; bears (4) are never derived from 'omnivore'.
OMNI_ORDERS = {'Primates': 2, 'Chiroptera': 2, 'Artiodactyla': 2, 'Rodentia': 2, 'Lagomorpha': 2, 'Columbiformes': 2, 'Galliformes': 2, 'Carnivora': 3}
OMNI_FAMILIES = {'Corvidae': 3, 'Procyonidae': 3, 'Canidae': 3, 'Mustelidae': 3}


def level(text, tax=None):
    text = text or ''; tax = tax or {}
    if tax.get('kingdom') == 'Plantae': return 1, 'a plant'
    if OMNI.search(text) and not APEX.search(text):
        if tax.get('family') in OMNI_FAMILIES: return OMNI_FAMILIES[tax['family']], 'an omnivore of the family %s (the master list puts it at %d)' % (tax['family'], OMNI_FAMILIES[tax['family']])
        if tax.get('family') == 'Ursidae': return None, 'a bear: the master list sets bears at 4 by hand'
        if tax.get('order') in OMNI_ORDERS: return OMNI_ORDERS[tax['order']], 'an omnivore of the order %s (the master list puts it at %d)' % (tax['order'], OMNI_ORDERS[tax['order']])
        return None, 'the page says omnivore and its group is not in the table'
    if APEX.search(text): return 4, 'the page names it an apex predator'
    if CARN.search(text): return 3, 'the page says it eats animals'
    if HERB.search(text): return 2, 'the page says it eats plants'
    if tax.get('order') in HERB_ORDERS: return 2, 'its order (%s) eats plants as a rule' % tax['order']
    return None, 'the page and the order do not settle what it eats'


RULES = (('a plant', 'plant'), ('an omnivore', 'omnivore-group'), ('the page names it an apex', 'apex-wording'), ('the page says it eats animals', 'carnivore-wording'), ('the page says it eats plants', 'herbivore-wording'), ('its order', 'order-default'))

def rule(why):
    """The short rule code (the `tlFrom.rule` a row stores, #1662) for what level() said."""
    return next((c for k, c in RULES if (why or '').startswith(k)), None)
