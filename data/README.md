# Star and planet data

`star_catalog.json`, which the page loads, is built from the files here:

    python3 data/build_catalog.py    # rebuild (standard library only, about a second)
    python3 data/check_catalog.py    # check it against well known stars and planets

| File in `sources/` | What it is | Where it came from (December 2026) |
|---|---|---|
| `census-20pc.csv.gz` | Every known star and brown dwarf within 20 parsecs | [Kirkpatrick et al. 2024](https://doi.org/10.3847/1538-4365/ad24e2), VizieR `J/ApJS/271/55/table4` |
| `cns5-25pc.csv.gz` | Nearby stars, used from 20 parsecs to 75 light years | Fifth Catalogue of Nearby Stars, updated version, `cns5update.main` at `https://dc.g-vo.org/tap` |
| `browndwarfs.csv.gz` | Brown dwarf spectral types | DwarfArchives, `browndwarfs.cat` at the same address |
| `nasa-exoplanets.csv.gz` | Confirmed planets | NASA Exoplanet Archive, table `pscomppars` |
| `mamajek-dwarfs.csv.gz` | Typical temperature and size by star type | [Eric Mamajek's table](https://www.pas.rochester.edu/~emamajek/EEM_dwarf_UBVIJHK_colors_Teff.txt) |
| `hygdata_v3.csv.gz` | Names, colors and visual magnitudes of brighter stars | [HYG database](https://github.com/astronexus/HYG-Database) v3, from the original site |
| `hyg_wikipedia_links.txt.gz`, `constellations.txt.gz` | Wikipedia links and constellation names | Carried over from the original site |
| `solar-system.json` | The Sun and its planets | Carried over from the original site |

Only the columns the script uses are kept, except in HYG.

Choices worth knowing about:

- Planets NASA marks as controversial are left out.
- Companions with no separate position are drawn as one object, such as Luhman 16 AB.
- Members of a close system share one distance, so measurement error doesn't pull them apart.
- Classes marked `(est.)` are worked out from brightness, not from a spectrum.
- Objects with no measured distance are left out.
