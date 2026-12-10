# UX Guidelines V4

## User journey

1. **Orient:** the overview explains what is ready and links to the next action.
2. **Configure:** AI Models makes connection state distinct from workflow/model readiness.
3. **Create:** choose a mode, enter a prompt, attach only the references that mode needs, and review
   the readiness message before queueing work.
4. **Monitor:** the queue shows persisted task states; unknown progress remains unknown instead of
   being presented as a fabricated percentage.
5. **Review and export:** library, project, and composition pages preserve the source/provenance of
   media and outputs.

## Page structure

- Use one clear page title and a short sentence describing the page's job.
- Put the main action near the relevant inputs and keep secondary actions visually quieter.
- Group fields by the user's decision sequence, not by internal service or database structure.
- Explain disabled actions beside the control or in the page guidance.
- Keep long pages scrollable at reduced window sizes.
- For empty states, offer the real next action (for example, create a project or import JSON).

## Prompt-first creation and references

- Prompt-only creation must remain possible in modes that support it.
- Character and scene/background references remain distinct and optional when the selected
  workflow permits them.
- AUTO I2V means the image is generated from a prompt; it does not mean a compatible image and
  video engine is automatically installed.
- The app must identify missing T2I and video profiles separately. Do not equate server
  connectivity with a ready generation pipeline.
- I2V requires an input image. The local FFmpeg Ken Burns option is a real local render, but it is
  not AI video generation.

## Project workflow

- A new project begins with a user-entered title and first-scene prompt; it creates a draft and
  does not silently queue work.
- The first scene uses AUTO I2V so the expected prompt-to-image path is explicit.
- Project scene edits create revisions. Existing outputs are retained according to project
  revision behavior.
- JSON import remains available for multi-scene projects.

## Status language

- Use “connected” only for a successful connectivity check.
- Use “ready” only when the selected operation has the required registered capability/profile.
- Show actionable missing prerequisites and distinguish blocked, waiting, running, completed, and
  failed states.
- Avoid success-shaped fallbacks, fabricated progress, and claims that a mock test proves a real
  AI generation succeeded.

## Current gaps

The shared foundation is in place, but the redesign is not complete across all 13 navigation
destinations. An onboarding wizard, consistent global notifications/diagnostics, and page-by-page
visual verification remain separate work and must not be described as shipped.
