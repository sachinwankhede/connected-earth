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
    def test_omnivore_is_left_to_a_person(self): self.assertIsNone(T.level('A forest omnivore.', {'order': 'Artiodactyla'})[0])
    def test_order_alone_for_a_butterfly(self): self.assertEqual(T.level('Pseudolycaena damo is a butterfly in the family Lycaenidae.', {'order': 'Lepidoptera'})[0], 2)
    def test_unclear_is_none(self):
        tl, why = T.level('A small bird.', {'order': 'Passeriformes'}); self.assertIsNone(tl); self.assertIn('do not settle', why)

if __name__ == '__main__': unittest.main()
