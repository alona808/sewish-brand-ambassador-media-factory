# SEWish Brand Ambassador Media Factory (DRAFT)

### *Capstone Proposal*

**Course:** [Production AI Agents for Generative Media](https://github.com/DataTalksClub/production-ai-agents-for-media-generation/tree/main) — DataTalks.Club × Nebius, 2026 cohort
**Status:** Module 1 proposal

## 1. Project idea and intended users

SEWish ([sewish.com](https://sewish.com)) offers digital sewing patterns and tutorials for home sewists, including beginners making baby clothing. Creating a consistent collection of promotional and instructional illustrations manually is time-consuming and difficult to scale across products and channels.

The project will build a Personalized Media Factory that generates branded 2D illustrations and short animated clips featuring **Lelya**, a miniature cartoon sewing tutor and brand ambassador. She interacts with sewing patterns, machines, thread spools, fabrics, tools and finished garments in illustrated sewing environments.

The intended users are the SEWish brand owner and beginner sewists. The assets are intended for social media, product promotion and supporting sewing tutorials. Generated illustrations will not replace technically accurate sewing patterns or validated instructions.

## 2. Media, dataset and consistency

- **Primary media:** 100 flat 2D cartoon illustrations from 100 distinct scene briefs.
- **Secondary media:** 10 short image-to-video clips derived from 10 accepted illustrations, targeting approximately 5–10 seconds each.
- **Input data:** JSON records based on SEWish's sewing domain, using original scene descriptions rather than customer data or proprietary pattern files.
- **Pilot:** 10 scene records for Module 1; expand to 100 for the capstone.

The source dataset uses three core fields:

| Field                 | Description                                               |
| --------------------- | --------------------------------------------------------- |
| `record_id`         | Stable unique identifier, `SW_001`–`SW_100`.         |
| `image_name`     | Marketing product names |
| `slogan`     | Brand slogan |
| `scene_description` | Sewing environment, objects and spatial relationships.    |
| `mascot_action`     | Lelya's action, position and relative scale in the scene. |

The inference dataset also contains the compiled `prompt` and `negative_prompt`. A selection of 10 record IDs will be designated for video generation.

Example source record:

```json
{
  "record_id": "SW_003",
  "scene_description": "A wide sewing shelf filled with upright spools of colorful thread and reels of ribbon. A tall turquoise thread spool occupies the right foreground.",
  "mascot_action": "Lelya stands on the shelf beside the turquoise spool, looking up at its top; she is shorter than the spool."
}
```

| Must stay consistent                                                                                          | May change across records                  |
| ------------------------------------------------------------------------------------------------------------- | ------------------------------------------ |
| Lelya's recognizable face, short orange-red curls, emerald-green eyes and warm fair skin                      | Sewing environment and surrounding objects |
| Open light-blue denim jacket, yellow T-shirt, cuffed light-blue jeans and yellow sneakers with white toe caps | Pose, expression and action                |
| Chibi body proportions, miniature scale relative to surrounding objects                                       | Camera framing, position and composition   |
| Flat colors, bold even outlines and simple 2D cartoon aesthetic                                               | Fabrics, sewing tools and garment colors   |

The character anchor and style are stored separately from scene data. Fixed prompts and seeds are baseline controls, not guarantees of visual identity. Alternative models or reference-conditioned generation will be tested if prompt-only generation is insufficient.
