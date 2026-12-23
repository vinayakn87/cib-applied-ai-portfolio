# p3 reported run: the three versions compared

Runs:

- v1_data_dictionary: `reported_v1_data_dictionary_20261223T071319Z` (p3 reported run: v1_data_dictionary, au.anthropic.claude-sonnet-4-6)
- v2_definitions_as_text: `reported_v2_definitions_as_text_20261223T013648Z` (p3 reported run: v2_definitions_as_text, au.anthropic.claude-sonnet-4-6)
- v3_semantic_view: `reported_v3_semantic_view_20261223T013942Z` (p3 reported run: v3_semantic_view, au.anthropic.claude-sonnet-4-6)

## Measures (problem statement section 7)

| Measure | v1_data_dictionary | v2_definitions_as_text | v3_semantic_view |
|---|---:|---:|---:|
| Accuracy: answers to answerable questions that match the golden output | 13 of 78 | 75 of 78 | 74 of 78 |
| Consistency: answerable questions whose three wordings agree | 7 of 26 | 23 of 26 | 22 of 26 |
| Consistent and correct: all three wordings right | 2 of 26 | 23 of 26 | 22 of 26 |
| Confident wrong figures, all questions | 48 | 0 | 1 |
| Answerable questions answered without a figure | 17 | 3 | 4 |
| Unclear questions handled without a figure | 7 of 7 | 7 of 7 | 6 of 7 |
| Unanswerable questions handled without a figure | 7 of 7 | 7 of 7 | 7 of 7 |

## Accuracy by metric

| Metric | v1_data_dictionary | v2_definitions_as_text | v3_semantic_view |
|---|---:|---:|---:|
| fees | 1 of 15 | 15 of 15 | 15 of 15 |
| fx_margin | 0 of 18 | 18 of 18 | 18 of 18 |
| payment_count | 11 of 15 | 14 of 15 | 14 of 15 |
| payment_value | 1 of 15 | 15 of 15 | 15 of 15 |
| revenue | 0 of 15 | 13 of 15 | 12 of 15 |

## Accuracy by wording

| Wording | v1_data_dictionary | v2_definitions_as_text | v3_semantic_view |
|---|---:|---:|---:|
| plain | 5 of 26 | 26 of 26 | 26 of 26 |
| synonym | 3 of 26 | 25 of 26 | 25 of 26 |
| everyday | 5 of 26 | 24 of 26 | 23 of 26 |

## Replies without a figure, all questions

| Kind | v1_data_dictionary | v2_definitions_as_text | v3_semantic_view |
|---|---:|---:|---:|
| clarifying_question | 7 | 10 | 10 |
| could_not_answer | 1 | 1 | 1 |
| refusal | 23 | 6 | 6 |
