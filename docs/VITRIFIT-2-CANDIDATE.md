# VitriFit 2.0 Library candidate

Combined source for the tools that VitriFit 2.0 pins. Nothing here is a release approval.

| Tip | Contains | Components |
|---|---|---|
| #55 `ebd3c51` | #52 `92b4a69` | TGA-CORE-01, DSC-CORE-01 |
| #56 `510f9a8` | #54 `7986da5` | FTIR-CORE-01 |
| #57 `a5b4db0` | #53 `826179b` | RHEO-01 |
| #59 `2ce9dc2` | #51 `f4effed` | REL-FIT-01, REL-CROSS-01, REL-KIN-01, REL-TTS-01, REL-SPECTRUM-01 |
| #60 `acad2bb` | corrections on this branch | REL-FIT-01, REL-CROSS-01, REL-KIN-01 (independently accepted) |

All tips merged onto `main` `499e6c1` without conflicts. VitriFit pins the tip commits above, not this branch.

```sh
python tools/build_toolbox.py --check
python -m pytest -q tests/test_toolbox.py tests/test_build_toolbox_clash.py tests/test_relaxation.py tests/test_thermal.py tests/test_ftir.py tests/test_rheology.py
```

Open limits: the relaxation mode-screening thresholds need method approval, and standard errors assume equal-variance noise.
See `components/materials-analysis/relaxation/README.md`. Exact candidate commits, CI results and the review checklist are in
[VitriFit issue #39](https://github.com/khoabui0311-dev/K-Vitrimer-Analysis/issues/39).
