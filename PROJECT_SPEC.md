
# Italian Tutor — Project Specification

## 1. Project Overview

Italian Tutor is a personal AI-powered Italian language learning
application focused on spoken communication, fluency, grammatical
accuracy, pronunciation, vocabulary and natural expression.

The application continuously adapts to the learner's performance,
recurring mistakes, vocabulary knowledge and learning progress.

## 2. Core Requirements

- Single-user application.
- Mobile-first responsive interface.
- Desktop browser support.
- Progressive Web App (PWA).
- Italian user interface.
- Italian conversations.
- Educational explanations in Turkish and Italian.
- Average daily usage: 10–15 minutes.
- Maximum planned session duration: 30 minutes.
- Target operating cost: EUR 0 per month.
- No paid API usage without explicit approval.

## 3. Learning Objectives

- Improve spontaneous Italian speaking.
- Improve grammatical accuracy.
- Reduce recurring mistakes.
- Improve pronunciation and listening comprehension.
- Reduce mental translation from Turkish.
- Develop active vocabulary.
- Improve sentence complexity.
- Learn natural everyday Italian.
- Improve professional and formal communication.
- Express complex thoughts and opinions confidently.

## 4. Real-Time Conversation

- Continuous bidirectional audio streaming.
- Automatic voice activity detection (VAD).
- No manual recording button for individual turns.
- Natural turn-taking.
- User interruption of AI speech (barge-in).
- Adjustable speaking speed and difficulty.
- Tolerance for natural thinking pauses.
- Echo cancellation and noise suppression.
- Audio buffering and playback management.
- Pause, resume and end conversation controls.
- Automatic reconnection and session recovery.
- Target response latency: 1–3 seconds.
- Session context compression when supported.
- Session resumption when supported.

## 5. Conversation Modes

- Free conversation.
- Daily life situations.
- Role-playing.
- Storytelling.
- Discussion and debate.
- Professional Italian.
- Informal and colloquial Italian.
- Grammar-focused conversation.
- Vocabulary activation.
- Targeted mistake revision.
- Listening comprehension.

Conversation topics must remain varied and engaging.

Previously identified weaknesses should be incorporated naturally
without making every conversation feel like an examination.

## 6. Initial Assessment

- Initial 10–15 minute assessment conversation.
- Estimated CEFR level.
- Grammar assessment.
- Vocabulary assessment.
- Pronunciation assessment.
- Fluency assessment.
- Listening comprehension assessment.
- Identification of initial learning priorities.
- Refine the assessment during the first 3–5 sessions.

CEFR estimates are educational indicators, not official certifications.

## 7. Recording and Transcription

- Record original user audio.
- Record AI audio when necessary.
- Preserve the original spoken sentences.
- Generate complete conversation transcripts.
- Store speaker identification.
- Store timestamps and audio references.
- Synchronize audio segments with transcript entries.
- Save conversation data incrementally.
- Support replay of relevant audio segments.
- Preserve data if the analysis fails.
- Avoid silently correcting original transcriptions.

## 8. Post-Conversation Analysis

Analyze each completed conversation for:

- Grammar.
- Pronunciation.
- Vocabulary.
- Fluency.
- Sentence structure.
- Naturalness.
- Listening comprehension when applicable.
- Communication effectiveness.
- Literal translation from Turkish.
- Appropriate language register.

For relevant sentences, provide:

- Original sentence.
- Grammatically corrected sentence.
- Natural Italian alternative.
- Explanation of the mistake.
- Related grammar topic.
- Alternative expressions.
- Audio timestamp.
- Error severity.
- Analysis confidence.

Natural alternatives should preserve the intended meaning.

Regional accents and valid linguistic variations must not
automatically be classified as errors.

Pronunciation analysis must use original audio evidence.
Uncertain observations must be explicitly identified.

## 9. Error Classification

Error categories include:

- Verb conjugation.
- Auxiliary verbs.
- Tense selection.
- Mood selection.
- Articles.
- Prepositions.
- Gender agreement.
- Number agreement.
- Pronouns.
- Clitic pronouns.
- Word order.
- Sentence structure.
- Vocabulary selection.
- Collocations.
- Pronunciation.
- Literal translation.
- Language register.
- Unnatural expressions.

Severity levels:

- Critical.
- High.
- Medium.
- Low.
- Suggestion.

Use standardized topic identifiers and prevent duplicate mistakes.

Track correct usage as well as incorrect usage.

Users must be able to dispute, dismiss or request reanalysis
of individual observations.

## 10. Fluency Analysis

Track where measurable:

- Speaking duration.
- Words per minute.
- Pause frequency.
- Pause duration.
- Filler words.
- Repetitions.
- Self-corrections.
- Sentence complexity.
- Communication breakdowns.
- Successful communication repair.

Distinguish natural pauses from fluency difficulties.

## 11. Vocabulary Learning

Maintain a personalized vocabulary database containing:

- Italian word or expression.
- Turkish meaning.
- Italian explanation.
- Example sentences.
- Related expressions.
- Collocations.
- Language register.
- First encounter.
- Last encounter.
- Correct usage count.
- Incorrect usage count.
- Review history.
- Learning status.

Vocabulary learning stages:

- New.
- Familiar.
- Supported usage.
- Spontaneous usage.
- Durable knowledge.

Distinguish passive vocabulary from active vocabulary.

Encourage spontaneous usage in future conversations.

Allow on-demand help in Turkish or Italian and save relevant
new expressions to the vocabulary database.

## 12. Adaptive Learning Engine

Maintain a persistent learning profile.

Identify:

- Recurring mistakes.
- Weak grammar topics.
- Previously mastered topics.
- Forgotten topics.
- Vocabulary weaknesses.
- Pronunciation weaknesses.
- Topics requiring revision.
- Learning opportunities.

Use deterministic Python logic to prioritize learning objectives.

Initial priority weights:

- Recurring mistakes: 30%.
- Due reviews: 25%.
- New vocabulary: 20%.
- New grammar structures: 15%.
- Less explored conversation topics: 10%.

Weights are configurable and may be refined using actual results.

Select approximately 2–3 learning objectives per conversation.

Adapt difficulty based on demonstrated performance.

Track correct usage relative to actual usage opportunities,
not only the total number of mistakes.

## 13. Personalized Lessons

Generate lessons based on actual learner weaknesses.

Each lesson should contain:

- Topic explanation.
- Relevant grammar rules.
- Examples.
- Common mistakes.
- Comparison with Turkish when useful.
- Everyday Italian examples.
- Examples from previous conversations.
- Written exercises.
- Spoken exercises.
- Answer explanations.

Verify learning through:

1. Lesson completion.
2. Written exercises.
3. Spoken exercises.
4. Guided conversation.
5. Spontaneous conversation.
6. Correct usage across different days and contexts.

Previously mastered topics must be reactivated when necessary.

## 14. Spaced Repetition

Initial review intervals:

- 1 day.
- 3 days.
- 7 days.
- 14 days.
- 30 days.

Adapt intervals according to performance.

Support grammar, vocabulary, expressions and pronunciation reviews.

## 15. Session Learning Summary

Show all identified mistakes while prioritizing a manageable
number of learning objectives.

Default recommendations:

- 3–5 priority mistakes.
- 5–8 vocabulary items.
- 1–2 personalized lessons.
- 5–10 exercises.
- 2–3 spoken exercises.
- 2–3 objectives for the next conversation.

These values must be configurable.

## 16. Listening Comprehension

- AI-generated stories and dialogues.
- Comprehension questions.
- Adjustable speaking speed.
- Different voices and accents when supported.
- Listening difficulty adaptation.
- Listening performance tracking.

## 17. Progress Tracking

Track:

- Total speaking time.
- Conversation frequency.
- Grammar accuracy.
- Recurring mistake frequency.
- Correct usage ratios.
- Vocabulary growth.
- Active vocabulary growth.
- Pronunciation development.
- Fluency development.
- Lesson completion.
- Review performance.
- Estimated CEFR development.

Generate weekly and monthly reports.

Perform standardized reassessments approximately every 30 days.

Assessment tasks should include:

- Past-event storytelling.
- Expressing opinions.
- Hypothetical situations.
- Problem-solving.
- Spontaneous vocabulary usage.
- Listening comprehension.
- Pronunciation and fluency.

## 18. Application Sections

- Conversazione
- Cronologia
- Le mie lezioni
- Vocabolario
- Ripasso
- I miei progressi
- Impostazioni

## 19. Technology Stack

Backend:

- Python 3.12
- FastAPI
- Uvicorn
- Google Gen AI SDK
- Pydantic
- Pytest

Frontend:

- HTML
- CSS
- Vanilla JavaScript
- Web Audio API
- WebSocket
- AudioWorklet
- Progressive Web App

Database and storage:

- PostgreSQL
- Supabase Database
- Supabase Storage
- Supabase Auth

Version control:

- Git
- Private GitHub repository

Deployment provider:

- To be determined after technical validation.

## 20. AI Models

Initial live conversation model:

- gemini-live-1

Initial analysis model:

- gemini-3.5-flash

Candidate fallback analysis model:

- gemini-2.5-flash

Models must be configurable through environment variables.

The fallback model requires validation before production use.

## 21. Architecture

Use a modular monolith architecture.

Backend responsibilities:

- Configuration.
- Authentication.
- Live conversation.
- Audio processing.
- Transcription.
- Grammar analysis.
- Pronunciation analysis.
- Fluency analysis.
- Vocabulary management.
- Learning engine.
- Lesson generation.
- Spaced repetition.
- Progress tracking.
- Persistence.
- API usage monitoring.

Keep AI prompts separate from application logic.

Keep business logic separate from API endpoints.

Use structured AI responses validated with Pydantic.

Use deterministic application logic for statistics and
learning prioritization wherever possible.

## 22. Proposed Database Entities

- user_profile
- sessions
- messages
- audio_segments
- assessments
- mistakes
- learning_topics
- topic_attempts
- vocabulary
- vocabulary_attempts
- lessons
- exercises
- review_schedule
- conversation_memory
- api_usage

The database schema will be refined during implementation.

## 23. Memory Management

Maintain separate memory for:

- Educational progress.
- Personal conversation context.

Retrieve only relevant context for each conversation.

Avoid sending the entire conversation history to the AI.

Support context summarization and prompt optimization.

## 24. Error Handling and Reliability

- Explicit request timeouts.
- Controlled retries.
- Exponential backoff.
- Rate-limit handling.
- Validated fallback models.
- Automatic WebSocket reconnection.
- Incremental conversation persistence.
- Pending analysis queue.
- Manual analysis retry.
- Structured error logging.
- Analysis version tracking.
- Prompt version tracking.
- Reanalysis support.

A failed analysis must never cause the deletion of a conversation.

## 25. API Usage and Cost Management

- Track requests.
- Track input tokens.
- Track output tokens.
- Track audio tokens when available.
- Track thinking tokens when available.
- Track model usage.
- Track session duration.
- Monitor available quotas.
- Prevent unnecessary requests.
- Prevent uncontrolled retry loops.
- Optimize context size.
- Optimize analysis requests.
- Display usage statistics.

Validate actual free-tier capacity with 5, 15 and 30-minute
conversation tests.

Do not automatically switch to paid services.

## 26. Security and Privacy

- Never expose API keys to the frontend.
- Store secrets in environment variables.
- Exclude secrets from version control.
- Require authentication before public deployment.
- Restrict database and storage access.
- Use HTTPS and secure WebSockets in production.
- Support data export.
- Support data deletion.
- Support database backups.
- Maintain database migrations.
- Avoid logging sensitive conversation content unnecessarily.

Default audio retention:

- Full conversation audio: 30 days.
- Important learning clips: retained until deleted.
- Transcripts and learning history: retained until deleted.

Retention settings must be configurable.

## 27. Fallback Conversation Architecture

If native real-time conversation becomes unavailable,
evaluate an alternative pipeline:

- Automatic voice activity detection.
- Speech-to-text.
- Text-based language model.
- Text-to-speech.
- Automatic audio playback.

Candidate technologies:

- Faster Whisper.
- Gemini transcription models.
- Gemini Flash models.
- Edge TTS.
- Local text-to-speech.

The fallback must preserve hands-free conversation where possible.

Availability, resource requirements and costs must be validated.

## 28. Testing

- Unit tests.
- Integration tests.
- Structured response validation.
- WebSocket connection tests.
- Audio streaming tests.
- Interruption tests.
- Reconnection tests.
- Data persistence tests.
- Learning engine tests.
- API failure tests.
- Quota tests.
- Mobile browser tests.
- Desktop browser tests.
- Long-session stability tests.

## 29. Development Roadmap

Phase 1: Development environment and API validation.
Phase 2: Real-time conversation engine.
Phase 3: Recording and transcription.
Phase 4: Post-conversation analysis.
Phase 5: Database and persistent memory.
Phase 6: Adaptive learning engine.
Phase 7: Lessons, vocabulary and spaced repetition.
Phase 8: Progress tracking and assessments.
Phase 9: Mobile-first interface and PWA.
Phase 10: Deployment, security and final validation.

## 30. Initial Non-Goals

- Native Android or iOS applications.
- Multi-user platform.
- Microservices.
- Kubernetes.
- Redis and Celery.
- React or other frontend frameworks.
- Vector databases.
- Model fine-tuning.
- Gamification.
- Paid infrastructure.

## 31. Outstanding Technical Validation

- Real-time microphone input.
- Bidirectional audio streaming.
- Automatic turn detection.
- AI speech interruption.
- Original audio transcription accuracy.
- Pronunciation analysis reliability.
- Actual API rate limits.
- 30-minute session stability.
- Free hosting WebSocket limitations.
- Mobile browser background and screen-lock behavior.
- Supabase free-tier capacity.
- Fallback model availability.

## 32. Acceptance Criteria

The application should:

- Support natural hands-free Italian conversations.
- Support sessions lasting up to 30 minutes.
- Preserve conversations reliably.
- Generate personalized educational feedback.
- Learn from previous sessions.
- Incorporate weaknesses into future conversations.
- Provide measurable learning progress.
- Work on mobile and desktop browsers.
- Operate within validated free-tier limits.
