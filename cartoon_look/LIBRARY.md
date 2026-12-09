# Diagram library

Every block is drawn in code in `cartoon_pilot.py` or `diagram_library.py`. No images, no network, no cost.

Rule: one name, one look. Two blocks never share geometry, so a video that uses two of them never shows the same shape twice.

Total: 35 blocks, 4 hook devices.

## metabolism

| block | what it shows |
| --- | --- |
| `amino_pool` | A pool of amino acids fed from food on one side and breakdown on the other. |
| `fat_vs_muscle` | Two tissues side by side: fibre packed muscle against fat cells. |
| `kidney` | Nitrogen leaving the body: what happens to protein you cannot use. |
| `liver_loop` | Gut, blood, muscle, liver: where amino acids go and how nitrogen leaves. |
| `mps_balance` | A balance scale: protein made on one side, protein broken down on the other. |
| `muscle` | A muscle cross-section: fascicles of fibres, one of them called out. |
| `ribosome` | A ribosome reading a strand and building a chain of amino acids. |
| `slow_release` | existing block |
| `villi` | Villi standing in the gut lumen, passing amino acids into the blood. |

## study

| block | what it shows |
| --- | --- |
| `bench` | The study bench: beds for the men, a rack of blood and muscle samples. |
| `biopsy` | A needle taking a muscle sample. |
| `dose_ladder` | A dose ladder: zero, twenty five, one hundred grams. |
| `error_bars` | Three results with their spread. |
| `meta_stack` | Many studies stacked into one answer. |
| `participants_grid` | The people in the study, one dot each. |
| `response_curve` | existing block |
| `short_window` | existing block |
| `study_design` | existing block |
| `timeline_dots` | When the samples were taken. |
| `two_arms` | Two groups, two doses, one comparison. |

## food

| block | what it shows |
| --- | --- |
| `cost_per_gram` | Cost against grams: the cheap way to hit a target. |
| `day_total` | existing block |
| `food_grid` | Where protein actually comes from, with grams per serving. |
| `label_read` | Reading the number on the back of the pack. |
| `meal_split` | The same total split across the day. |
| `myth_plate` | existing block |
| `per_100kcal` | Two foods compared per hundred calories. |
| `scoop` | A scoop of powder against a real serving of food. |

## evidence

| block | what it shows |
| --- | --- |
| `citation_card` | The paper behind the claim. |
| `clock_24h` | A full day, and the small window that got measured. |
| `effect_size` | How much bigger the response was. |
| `myth_fact_split` | Two halves: what people say, and what the data says. |
| `not_shown` | What the study did not measure. |
| `question_card` | An open question with options. |
| `scale_up` | A small effect seen up close. |

## hooks (first 2.6 s of a video)

| hook | what it does |
| --- | --- |
| `slam` | claim card slams in, gets slashed, MYTH stamp lands |
| `stamp` | claim card, then a WRONG stamp lands on it |
| `question` | question mark, the claim, then the real question |
| `split` | you heard / the data, two panels sliding apart |

A script picks one with `"hook": "slam"` and `"hook_text": "30 g PER MEAL"` on the first scene's `cartoon` block.
