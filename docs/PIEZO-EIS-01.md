# PIEZO-EIS-01: time scales and transport from the impedance of a piezoionic cell

Tool: `toolbox/kpa_piezo_eis.mjs` (experimental). Source: `sources/thuan-electrochemistry/modules/Piezo.mjs`, functions `cpeC`, `eisTimes`, `apparent`, `interfaceOf`, `ionPair` by Thuan PHAM (LPPI, CY Cergy Paris Université), used with the author's permission as confirmed by the repository owner; no open-source licence is asserted. The five source blocks are copied by line range and tested to be unchanged. Phong's archive (SciPlot, MIT) has no code for this subject.

## Methods

P: fitted values; R_b gel in series, R_p and Q, n (or C) the arc; k cell constant; A one electrode; ℓ electrode spacing.

| Quantity | Equation | Unit | Basis | Assumes | Independent check in the test |
|---|---|---|---|---|---|
| σ | k/R_b | S cm⁻¹ | derived | R in series is the gel alone (no leads, contacts) | dimensions |
| C, Hsu–Mansfeld | Q^(1/n) R_p^((1−n)/n) | F, cell | exploratory for n < 1 | time constants spread through a layer | peak of −Im Z |
| C, Brug | Q^(1/n) (1/R_b + 1/R_p)^((n−1)/n) | F, cell | derived | time constants spread along the electrode | peak of Im Y |
| τ interface | (R_p Q)^(1/n) | s | derived | | peak of −Im Z |
| τ charging | R_b C (Brug) | s | derived | R_p ≫ R_b; otherwise a warning with the difference | circuit algebra |
| τ voltmeter | R_in C (Brug) | s | derived | R_b ≪ R_in ≪ R_p; otherwise a warning with the factor | discharge integrated in time |
| C, r_ct per electrode | 2C/A; R_p A/2 | F cm⁻², Ω cm² | derived; C exploratory for a CPE with n < 1 and an arc | two equal electrodes | two interfaces in series, for any n |
| j₀ | RT/(nF r_ct) | A cm⁻² | exploratory | R_p is charge transfer alone | slope of Butler–Volmer at η = 0 |
| k⁰ | j₀/(nFc) | cm s⁻¹ | exploratory | dissolved couple, both forms at c | value by hand |
| D, W | [√2 RT/(n²F²Acσ_W)]², a metal couple without the factor 2 | m² s⁻¹ | exploratory | equal D of both forms; supporting electrolyte | numerical diffusion between two electrodes |
| D, Ws | (ℓ/2)²/τ | m² s⁻¹ | exploratory | as above | same; the whole spacing disagrees with it |
| D ambipolar from τ_d | L²/(π²τ_d) | m² s⁻¹ | exploratory | slowest diffusion between two walls sets the decay | numerical diffusion |
| D poroelastic from τ_r | ℓ_drain²/τ_r | m² s⁻¹ | exploratory | order of magnitude, the factor is not known | value by hand |
| D₊ + D₋ | σRT/(F²cx) | m² s⁻¹ | exploratory | one dilute 1:1 salt; ionicity x is typed | linear Nernst–Planck–Poisson |
| D₊, D₋, t | roots with D_amb = 2D₊D₋/(D₊ + D₋) | m² s⁻¹ | exploratory | as above, neutral gel; which ion is faster is not known | same |

An arc whose top, or an R-CPE whose corner (|Z_CPE| = R_b), lies outside of the fitted frequencies turns "derived" into "exploratory" and is named.

**Match of the fit.** The caller must state it (`fit.matches`). A curve that misses the points gives no value at all, only the reason. The judgement is that of the fitting program; for EIS-01 it is the limit it already has, three times the scatter of the points and at least 0.6 % of |Z|. A fit inside of this limit can still be the wrong circuit.

**Which resistance is the gel** is the user's statement. For every arc the tool names the other reading: the conductivity k/R_p and, for an ideal capacitance only, the relative permittivity C k/ε₀ that the gel would have if the arc were its own. No limit is applied. A lowest plausible double-layer capacitance is not used: it depends on electrode, electrolyte and coverage, and no source valid for these cells was found.

**Errors.** First order, by numerical derivatives of the source functions. EIS-01 returns no covariances, so a quantity of several fitted parameters gets the sum of the absolute terms: an upper bound for any correlation, labelled so. In 80 fits of noisy synthetic spectra it lies above the scatter. Errors of area, concentration and ionicity are not included.

## Defects of the bare functions, handled in the wrapper

| Input | Source | Wrapper |
|---|---|---|
| R_p missing, NaN, negative, or its name misspelt | the cell is called "blocking" | refused |
| n > 1, text, infinite values | a number or NaN | refused |
| temperature or electrons missing | 25 °C and 1 without a word | the quantity is withheld and says what to enter |
| ionicity missing | 1 without a word | refused |
| the same element twice, R1-p(R1,CPE1) | (circuit not checked) | refused |
| lowest frequency missing | the check for an open arc is skipped | refused |
| Wo element | D from half the electrode spacing | refused |
| Warburg and ion D in cm² s⁻¹, transient D in m² s⁻¹ | mixed | all in m² s⁻¹ |

## Not offered (blocked)

| What | Needed to unblock |
|---|---|
| Two arcs, or an arc followed by a CPE | a rule for which arc is the gel, from other data (thickness or electrode series) |
| Wo: D | the thickness of the layer that stores the ions |
| k⁰ of a metal and its ion | a standard concentration and a transfer coefficient, as a stated convention |
| "blocking / slow / quasi-reversible / fast" | a reference for the limits 10⁻⁶ and 10⁻³ A cm⁻² |
| Ranges of plausible D (10⁻¹² to 10⁻¹⁰ m² s⁻¹) used by the page to accept a mechanism | a reference per material |
| Comparison with a real cell | owner's EIS and voltage recordings of one cell, two thicknesses |

## Literature

"Read" means the full text was read; "abstract/summary" means a search result was read; "not opened" means the citation is from general knowledge. A reviewer with access should confirm the last two kinds. The numerical checks above do not depend on them.

- CPE capacitances, read: [Orazem et al. 2013](https://hal.sorbonne-universite.fr/hal-00804229v1/document) (doi 10.1149/2.033306jes). Eq. 11 is the Hsu–Mansfeld form (their eq. 3), eq. 17 and 18 the Brug forms (their eq. 20 and 5), the same as here. The paper recommends the Brug forms for time constants spread along the surface. For a spread through a layer it prefers a power-law model and finds the Hsu–Mansfeld value too large: oxide films came out about 9 and 14 times too thin. It "should not be used to determine the dielectric constant". So C from Hsu–Mansfeld and C per electrode area are exploratory for n < 1, and no permittivity is given for a CPE. The power-law model needs resistivities of the layer that a circuit fit does not give; it is not offered.
- Brug form for a double layer, read: [Gharbi et al. 2020](https://hal.sorbonne-universite.fr/hal-02632313v1/document), eq. 5.
- Brug et al. 1984, Hsu and Mansfeld 2001: not opened; their equations are taken from the paper above.
- Ambipolar D of a 1:1 salt: summary of [MIT 10.626 lecture 22](https://ocw.mit.edu/courses/10-626-electrochemical-energy-systems-spring-2014/383ef68c31f77eefcefaf4737392f4f4_MIT10_626S14_Lec22_Homg.pdf).
- Restricted diffusion: summary of [Salt diffusion coefficients in block copolymer electrolytes](https://iopscience.iop.org/article/10.1149/1.3563802); Newman and Chapman 1973, not opened.
- Warburg coefficient, r_ct and k⁰: Bard and Faulkner, *Electrochemical Methods*, not opened. Some papers on dummy cells call the whole spacing the diffusion length; the numerical solution here supports half of it.
- Piezoionic response of gels: [Dobashi et al. 2022](https://www.pubmed.gov/35482868/), abstract. It gives no equation used here.
