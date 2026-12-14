# PUB-CORE-01 — experimental publication toolkit

New standalone Python module. Uses Matplotlib public API. No scientific calculations, re-fitting or consumer project changes. Install compatible Matplotlib and Pillow in an isolated environment. Run from repository root on Linux/macOS:
```bash
PYTHONPATH=components/publication python -m unittest discover -s tests -p test_publication.py -v
```
PowerShell: `$env:PYTHONPATH="components/publication"; python -m unittest discover -s tests -p test_publication.py -v`

API: size_inches(width_mm,height_mm); validate_mosaic(rows); publication_style(font_pt=8) context; create_mosaic(rows,width_mm,height_mm,**kwargs); save_exact(fig,path,width_mm,height_mm,dpi=300). Create the figure inside the style context and export before leaving. Full-canvas export intentionally overrides tight crop. For raster output a backend can truncate fractional pixels; allow one pixel difference, not a change to the requested physical figure size. SVG uses live text; font must exist on recipient machine. PDF/TIFF are supported by API but not independently tested here.

3 unit tests passed on Linux with Matplotlib 3.10.8: size, mosaic, and actual PNG/SVG export + context restoration. See PUBLICATION-SOURCE.json. No proof of journal compliance or publication visual quality. No automatic font/layout overlap checking, panel letters, raster compression policy, or integration yet. Not READY.
