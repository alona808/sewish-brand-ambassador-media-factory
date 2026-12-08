# Sewish Brand Ambassador Media Factory

> A capstone project for the [Production AI Agents for Media Generation](https://github.com/DataTalksClub/production-ai-agents-for-media-generation) course by DataTalks.Club.

## Project Overview

An AI-powered media generation pipeline for © 2026 SEWish, featuring Lelya, a 2D cartoon mascot who explores sewing environments and act as a brand tutor.

The goal is to generate visually consistent illustrations and short animated videos for educational and promotional content.

## Current Status — Module 1

- Generated 10 illustrations with SANA using Nebius Serverless AI GPU Jobs.
- Implemented batch inference, output storage and runtime metrics collection.
- Established a recognizable character identity.
- Identified opportunities to improve character consistency, scale and scene accuracy.

## Planned Development

- Generate 100 illustrations and 10 short animated videos.
- Implement agent orchestration and MCP tools.
- Introduce automated quality evaluation and regeneration.
- Track generation performance, reliability and cost per asset.

See the [Capstone Proposal](docs/capstone_proposal.md) for the full project scope.

## License

The software and general technical documentation are released under the MIT License.

SEWish branding, Lelya's brand-specific character artwork, proprietary sewing patterns, tutorials, and designated brand assets are not included in the MIT License grant.

All applicable rights in these materials are reserved. See SEWish Brand Assets and Trademark Notice for details.

© 2026 sewish.com

## Repository schema

```text
.
├── .venv/
├── .vscode/
│   └── settings.json
├── analysis/
│   └── costs.py
├── configs/
├── data/
│   ├── prompts_batch_of_10.json
│   └── sample-briefs-10-images.json
├── deploy/
│   └── docker/
│       ├── Dockerfile
│       ├── Dockerfile.bad
│       └── requirements.txt
├── docs/
│   ├── architecture.md
│   ├── capstone_proposal.md
│   └── project_improvements_automation.md
├── notebooks/
│   ├── nb-initial-image-prompts-endpoint.ipynb
│   └── nb-measuring-costs.ipynb
├── outputs/
├── prompts/
│   ├── character_anchor.md
│   ├── negative_prompt.md
│   ├── scene_action.md
│   └── video_motion.md
├── runs/
├── scripts/
│   ├── download_job_results.sh
│   ├── submit_image_job.sh
│   └── terminal_command.md
├── src/
│   └── media_agent/
│       ├── __init__.py
│       ├── assets/
│       │   ├── fonts/
│       │   │   ├── Inter-Bold.ttf
│       │   │   ├── Inter-Medium.ttf
│       │   │   ├── Inter-Regular.ttf
│       │   │   └── OFL.txt
│       │   └── palette.css
│       ├── cli.py
│       ├── generation/
│       │   ├── common.py
│       │   ├── image.py
│       │   └── models.py
│       ├── orchestration/
│       │   └── batch_inference.py
│       └── rendering/
│           └── share_card.py
├── tests/
│   └── test_media_gen.py
├── .dockerignore
├── .env
├── .env.example
├── .gitignore
├── LICENSE
├── module.yaml
├── pyproject.toml
├── README.md
├── uv.lock
```

The tree lists the project files, including root metadata (`LICENSE`,
`README.md`, and `module.yaml`). Root entries follow the order shown in the
workspace Explorer. `.venv/`, `configs/`, `outputs/`, `runs/`, and the two
temporary folders are shown as top-level entries; generated or local contents
are not expanded.
