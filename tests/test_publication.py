import tempfile
import unittest
from pathlib import Path
import xml.etree.ElementTree as ET
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image
from publication import create_mosaic, publication_style, save_exact, size_inches, validate_mosaic


class PublicationTests(unittest.TestCase):
    def test_size(self):
        self.assertEqual(size_inches(25.4, 50.8), (1, 2))
        for x in [0, -1, float("nan"), float("inf")]:
            with self.assertRaises(ValueError):
                size_inches(x, 90)

    def test_mosaic(self):
        self.assertEqual(validate_mosaic([["A", "B"], ["C", "C"]]), ["A", "B", "C"])
        for rows in [[[]], [["A", "B"], ["B", "A"]], [["A"], ["B", "C"]], [["."]]]:
            with self.assertRaises(ValueError):
                validate_mosaic(rows)

    def test_context_and_export(self):
        prior = matplotlib.rcParams["font.size"]
        with tempfile.TemporaryDirectory() as tmp, publication_style(8):
            self.assertEqual(matplotlib.rcParams["font.size"], 8)
            fig, axes = create_mosaic([["A", "B"], ["C", "C"]], 170, 90)
            try:
                for ax in axes.values():
                    ax.plot([0, 1], [1, 0])
                    ax.set_xlabel("Time (s)")
                png = save_exact(fig, Path(tmp)/"plot.png", 170, 90)
                with Image.open(png) as im:
                    expected = (170/25.4*300, 90/25.4*300)
                    self.assertTrue(all(abs(a-b) <= 1 for a,b in zip(im.size, expected)))
                svg = save_exact(fig, Path(tmp)/"plot.svg", 170, 90)
                root = ET.parse(svg).getroot()
                self.assertAlmostEqual(float(root.attrib["width"][:-2]), 170/25.4*72, places=4)
                self.assertAlmostEqual(float(root.attrib["height"][:-2]), 90/25.4*72, places=4)
                self.assertTrue(any(x.tag.endswith("}text") for x in root.iter()))
                with self.assertRaises(ValueError):
                    save_exact(fig, Path(tmp)/"wrong.png", 100, 90)
            finally:
                plt.close(fig)
        self.assertEqual(matplotlib.rcParams["font.size"], prior)

    def test_close_option_bounds_open_figures(self):
        """QA-25-01: 50 exports with close=True leave no figure open."""
        import warnings
        plt.close("all")
        with tempfile.TemporaryDirectory() as tmp, warnings.catch_warnings():
            warnings.simplefilter("error", RuntimeWarning)
            for k in range(50):
                fig, _ = create_mosaic([["A"]], 40, 30)
                save_exact(fig, Path(tmp)/f"p{k}.png", 40, 30, dpi=50, close=True)
            self.assertEqual(plt.get_fignums(), [])
            fig, _ = create_mosaic([["A"]], 40, 30)
            save_exact(fig, Path(tmp)/"kept.png", 40, 30, dpi=50)
            self.assertEqual(len(plt.get_fignums()), 1)  # default unchanged: caller closes
            plt.close(fig)


if __name__ == "__main__":
    unittest.main()
