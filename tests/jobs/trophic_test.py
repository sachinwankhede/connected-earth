"""lib/trophic.py: the level of an animal from its page and its order; unclear cases get none (owner 8 Dec)."""
import os, sys, unittest
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'lib'))
import trophic as T

class Level(unittest.TestCase):
    def test_plant(self): self.assertEqual(T.level('x', {'kingdom': 'Plantae'})[0], 1)
    def test_page_says_plant_eater(self): self.assertEqual(T.level('The pika is a herbivore of the high mountains.', {'order': 'Lagomorpha'})[0], 2)
    def test_page_says_it_eats_animals(self): self.assertEqual(T.level('The shrew is an insectivore.', {'order': 'Eulipotyphla'})[0], 3)
    def test_predator_words_beat_the_order(self): self.assertEqual(T.level('A small predator of rodents.', {'order': 'Rodentia'})[0], 3)
    def test_apex(self): self.assertEqual(T.level('The tiger is an apex predator.', {})[0], 4)
    def test_omnivore_follows_its_group(self):
        self.assertEqual(T.level('A forest omnivore.', {'order': 'Artiodactyla'})[0], 2)
        self.assertEqual(T.level('An omnivore.', {'order': 'Carnivora', 'family': 'Procyonidae'})[0], 3)
        self.assertEqual(T.level('An omnivorous bird.', {'order': 'Passeriformes', 'family': 'Corvidae'})[0], 3)
    def test_omnivore_of_an_unlisted_group_or_a_bear_is_left_to_a_person(self):
        self.assertIsNone(T.level('An omnivorous bird.', {'order': 'Passeriformes', 'family': 'Pycnonotidae'})[0])
        self.assertIsNone(T.level('An omnivore.', {'order': 'Carnivora', 'family': 'Ursidae'})[0])
    def test_order_alone_for_a_butterfly(self): self.assertEqual(T.level('Pseudolycaena damo is a butterfly in the family Lycaenidae.', {'order': 'Lepidoptera'})[0], 2)
    def test_order_alone_for_a_parrot(self): self.assertEqual(T.level('The rose-ringed parakeet is a medium-sized parrot.', {'order': 'Psittaciformes'})[0], 2)   # all 10 parrot rows are 2 (25 Dec)
    def test_unclear_is_none(self):
        tl, why = T.level('A small bird.', {'order': 'Passeriformes'}); self.assertIsNone(tl); self.assertIn('do not settle', why)

if __name__ == '__main__': unittest.main()
