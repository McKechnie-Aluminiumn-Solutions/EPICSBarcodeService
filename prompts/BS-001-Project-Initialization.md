# GitHub Copilot Agent Task
# BS-001: Barcode Service Project Initialization
## Revision 2: Integrated Project Initialization and Prompt Execution Governance

### 1. Objective

Inspect the existing experimental barcode service located in `./IMPORT` and use it as the foundation for a new, maintainable, production-oriented barcode image service.

Initialize the new project in the repository root.

The implementation must include:

1. A functional barcode generation service based on the existing implementation.
2. A maintainable application structure.
3. Docker deployment support.
4. Appropriate project configuration and dependency management.
5. A comprehensive root-level `README.md`.
6. Root-level `AGENTS.md` instructions.
7. A persistent prompt execution and response history.
8. Architecture, API, integration, user, deployment, and management documentation.
9. Project-specific agent skills where justified.
10. Automated testing and validation.

The existing implementation is experimental reference material. It must be inspected before making architectural decisions.

Preserve its useful functionality without automatically preserving experimental limitations.

---

## 2. Operating Authority and Boundaries

You are authorized to:

- Inspect the existing repository.
- Read all relevant files under `./IMPORT`.
- Identify the existing application architecture and functionality.
- Create the new project structure in the repository root.
- Reuse or refactor the existing implementation.
- Create application configuration and dependency files.
- Create Docker deployment artifacts.
- Create project documentation.
- Create project-specific agent instructions and skills.
- Implement appropriate automated tests.
- Execute local build and test commands where supported.

You must not:

- Delete or modify the original files under `./IMPORT`.
- Assume the experimental implementation is production-ready.
- Replace existing root-level files without inspecting them.
- Delete unrelated repository content.
- Introduce unnecessary frameworks or dependencies.
- Invent undocumented barcode capabilities.
- Claim that testing or deployment succeeded without execution evidence.
- Deploy to external or production infrastructure.
- Commit or push changes unless separately instructed.

Prefer incremental, maintainable changes.

Preserve existing functionality unless a change is necessary and its justification is documented.

---

## 3. Mandatory Prompt Execution and Response Convention

This section establishes a permanent repository-wide requirement.

The convention MUST be incorporated into:

- Root-level `AGENTS.md`.
- `prompts/README.md`.
- Relevant project-specific skills.
- Future development prompts.

### 3.1 Execution Command

When instructed to execute a prompt using:

`execute {the-prompt-file}.md`

The agent MUST:

1. Locate the specified prompt in `./prompts/`.
2. Read the entire prompt before beginning implementation.
3. Execute the instructions contained in the prompt.
4. Create a response file in the same `./prompts/` directory.
5. Follow the exact response filename transformation defined below.
6. Record implementation results and validation evidence.
7. Create the response even if execution fails or is blocked.

The response file is a mandatory deliverable.

A chat response alone does not satisfy this requirement.

### 3.2 Mandatory Response Filename Rule

The response filename MUST be derived directly from the executed prompt filename.

**Remove the final `.md` extension from the prompt filename and replace it with `.response.md`.**

The filename transformation is:

`filename.md` → `filename.response.md`

The agent MUST preserve the original filename exactly, including:

- Capitalization.
- Punctuation.
- Task identifiers.
- Version identifiers.
- Any additional periods within the filename.

Only the final `.md` extension is replaced.

### 3.3 Filename Examples

| Executed Prompt | Required Response |
|---|---|
| `BS-001.md` | `BS-001.response.md` |
| `BS-001-project-initialization.md` | `BS-001-project-initialization.response.md` |
| `API-02.validation.md` | `API-02.validation.response.md` |
| `Docker-R2.1.md` | `Docker-R2.1.response.md` |

### 3.4 Prohibited Filename Patterns

The following are incorrect:

- `BS-001.md.response.md`
- `BS-001-response.md`
- `BS-001-results.md`
- `responses/BS-001.response.md`
- `requests/BS-001.md`

Do not create separate `requests/` or `responses/` directories.

Both files must reside directly inside `./prompts/`.

### 3.5 Mandatory Response Content

Every response file MUST contain:

1. Task identifier.
2. Original prompt filename.
3. Execution status.
4. Summary of work performed.
5. Files created.
6. Files modified.
7. Important implementation decisions.
8. Tests executed.
9. Actual test results.
10. Errors or failures.
11. Outstanding blockers.
12. Remaining work.
13. Final task status.

Execution status must be one of:

- COMPLETE
- PARTIALLY COMPLETE
- FAILED
- BLOCKED

Clearly distinguish:

- Verified results.
- Reported but unverified results.
- Assumptions.
- Recommendations.

### 3.6 Failure and Blocker Handling

The response file MUST be created even when:

- Implementation fails.
- A required dependency is unavailable.
- Docker is unavailable.
- Tests fail.
- Permissions prevent an operation.
- The task is only partially completed.

Do not abandon response documentation because the task was unsuccessful.

Where practical, create the response file early and update it as work progresses.

If writing the response file itself is impossible, report the exact filesystem or permission limitation in the chat response.

### 3.7 Completion Requirement

**A prompt execution is not complete until its correctly named response file exists in `./prompts/`.**

The agent MUST verify that:

1. The response file exists.
2. The filename is correct.
3. The file is in the correct directory.
4. The content reflects the actual execution results.

This requirement supersedes conflicting prompt-response conventions.

---

## 4. Phase 1: Inspect the Existing Implementation

Begin by examining the repository root and the complete `./IMPORT` directory.

Do not modify the original implementation.

### 4.1 Application Architecture

Identify:

- Programming language and runtime.
- Application framework.
- Entry points.
- Dependency management.
- Configuration mechanisms.
- Existing API implementation.
- Barcode generation libraries.
- Image rendering and response handling.
- Existing logging and exception handling.
- Existing tests and documentation.
- Existing deployment mechanisms.

### 4.2 Barcode Functionality

Determine which barcode formats are supported.

Potential formats include:

- Code 128
- Code 39
- EAN-13
- EAN-8
- UPC-A
- QR Code
- Data Matrix

These are examples only.

Do not assume support unless the existing implementation provides it or support is explicitly implemented and tested.

Identify:

- Supported barcode symbologies.
- Required input parameters.
- Optional rendering parameters.
- Output image formats.
- Barcode dimensions and scaling.
- Human-readable text options.
- Error handling.
- Input validation.
- Existing API endpoints.
- Response content types.
- Authentication or authorization requirements.

Determine whether the existing implementation supports direct image responses suitable for embedding in other applications.

### 4.3 Existing Integration Contracts

Identify existing request and response contracts.

Pay particular attention to:

- URL structures.
- Query parameters.
- HTTP methods.
- Image MIME types.
- Error responses.
- Barcode value encoding.
- Compatibility with browser image elements.
- Compatibility with reporting applications.

Existing integrations should remain compatible wherever practical.

If changes are necessary, document them clearly.

### 4.4 Dependency and Security Review

Identify:

- Outdated dependencies.
- Unsupported packages.
- Hardcoded configuration.
- Embedded credentials.
- Unsafe input handling.
- Unnecessary filesystem access.
- Temporary-file dependencies.
- Potential denial-of-service risks from unbounded image generation.

Do not copy experimental secrets or credentials into the new application.

### Phase 1 Deliverable

Create:

`documentation/legacy-implementation-review.md`

Include:

1. Existing architecture.
2. Functional inventory.
3. Reusable components.
4. Known limitations.
5. Identified security concerns.
6. Recommended implementation approach.
7. Compatibility considerations.
8. Unresolved questions.

---

## 5. Phase 2: Initialize the New Project

Create the new application in the repository root.

Do not create another nested project root unless the existing implementation provides a compelling technical reason.

### 5.1 Required Repository Structure

The resulting structure should follow this general arrangement:

**Repository root**

- `README.md`
- `AGENTS.md`
- `.gitignore`
- `.dockerignore`
- `Dockerfile`
- `compose.yaml`
- Application source directory
- Application dependency and configuration files
- `IMPORT/`
- `prompts/`
- `documentation/`
- `skills/`
- `tests/`

Additional files and directories may be introduced when justified.

### 5.2 Technology Selection

Prefer retaining the existing language and framework when appropriate.

If modernization is required:

- Explain the reason.
- Prefer actively maintained dependencies.
- Avoid unnecessary architectural complexity.
- Preserve established API behavior where practical.
- Document significant changes.

Do not introduce a database unless the application requires one.

Do not introduce a frontend merely for administrative convenience.

The primary objective is a reliable HTTP barcode image service.

### 5.3 Application Design

Organize the implementation to separate:

- HTTP request handling.
- Input validation.
- Barcode generation.
- Image rendering.
- Configuration.
- Error handling.
- Logging.

The exact module structure should reflect the selected language and framework.

Prefer stateless operation.

Generate barcode images in memory where supported.

Avoid persistent storage unless required by existing functionality.

---

## 6. Phase 3: Barcode API

Implement or preserve the existing barcode API.

The service should support direct HTTP retrieval of barcode images.

Where compatible with the existing implementation, support integration patterns such as:

`GET /barcode?value=123456789&format=code128`

This URL is illustrative, not a mandatory replacement for existing routes.

### 6.1 API Requirements

1. Validate all request parameters.
2. Validate supported barcode formats.
3. Validate barcode values according to symbology requirements.
4. Return the correct image MIME type.
5. Return appropriate HTTP status codes.
6. Return useful error messages without exposing internal details.
7. Avoid unnecessary filesystem writes.
8. Apply reasonable limits to image dimensions and input length.
9. Support concurrent requests safely.
10. Preserve existing API contracts wherever practical.

### 6.2 Operational Endpoints

Where appropriate, provide:

- `/health` for service health.
- `/ready` for readiness.

Keep health checks lightweight.

Do not introduce external dependencies solely to implement health checks.

### 6.3 API Documentation

Where supported by the selected framework, provide machine-readable API documentation such as OpenAPI.

Otherwise, document the API manually.

---

## 7. Phase 4: Docker Deployment

Create a Docker deployment suitable for a standalone barcode image service.

Required files:

- `Dockerfile`
- `.dockerignore`
- `compose.yaml`

### 7.1 Docker Requirements

1. Use an appropriate maintained runtime image.
2. Prefer a multi-stage build when it materially improves the result.
3. Run the application as a non-root user.
4. Use explicit dependency versions or reproducible dependency locking.
5. Expose the application through a configurable host port.
6. Configure an appropriate container health check.
7. Support environment-based configuration.
8. Ensure application logs are available through Docker logging.
9. Avoid unnecessary persistent volumes.
10. Keep the resulting image reasonably small.
11. Ensure graceful container shutdown.
12. Do not embed credentials or secrets.

Use a sensible default internal listening port, such as `8000`, if the existing application has no established port.

Preserve existing port conventions where practical.

### 7.2 Docker Compose

The Compose configuration should:

- Define the barcode service.
- Support configurable port mapping.
- Include a health check.
- Include an appropriate restart policy.
- Avoid unnecessary supporting services.
- Support local development and standalone deployment.

### 7.3 Docker Validation

Where Docker is available:

1. Build the image.
2. Start the service.
3. Check container health.
4. Exercise the barcode API.
5. Validate an actual generated image.
6. Stop the test deployment cleanly.

If Docker is unavailable, validate the configuration where possible and explicitly report the limitation.

Do not claim successful Docker deployment without performing the relevant tests.

---

## 8. Phase 5: README.md

Create a comprehensive root-level `README.md`.

It must include:

1. Project name and purpose.
2. Project overview.
3. Supported barcode formats.
4. Key features.
5. Technology stack.
6. Repository structure.
7. Prerequisites.
8. Local installation.
9. Local development.
10. Application configuration.
11. API usage examples.
12. Docker build instructions.
13. Docker Compose deployment.
14. Health checks.
15. Testing instructions.
16. Troubleshooting.
17. Documentation links.
18. Project limitations.
19. Maintenance guidance.

All commands must reflect the actual implementation.

Do not include hypothetical commands presented as working instructions.

---

## 9. Phase 6: AGENTS.md

Create a root-level `AGENTS.md`.

This file establishes persistent instructions for GitHub Copilot and other compatible coding agents working in the repository.

### 9.1 Project Understanding

Before making changes, agents must:

- Read `README.md`.
- Read relevant documentation.
- Inspect the affected implementation.
- Review existing tests.
- Follow established project conventions.

### 9.2 Scope Control

Agents must:

- Preserve existing working functionality.
- Avoid unrelated refactoring.
- Respect established API contracts.
- Avoid unnecessary dependencies.
- Keep changes focused on the assigned task.
- Preserve `./IMPORT` as read-only historical reference material.

### 9.3 Documentation

Agents must update relevant documentation whenever changes affect:

- Architecture.
- API behavior.
- Configuration.
- Deployment.
- Integration.
- Operational procedures.

### 9.4 Testing

Agents must:

- Run relevant tests.
- Report actual test results.
- Identify tests that could not execute.
- Avoid claiming success without evidence.

### 9.5 Mandatory Prompt Response Rules

The root-level `AGENTS.md` MUST explicitly include the complete requirements from Section 3.

In particular:

**When instructed to execute `filename.md`, the agent must write `prompts/filename.response.md`.**

The agent must remove the final `.md` extension and replace it with `.response.md`.

Do not append `.response.md` to the existing `.md` extension.

Do not use separate response directories.

Every executed prompt must produce a persistent response file.

### 9.6 Skill Usage

Agents must inspect relevant project skills before performing tasks covered by those skills.

Skills must not override the repository's safety, testing, or documentation requirements.

---

## 10. Phase 7: Prompts Directory

Create:

`prompts/`

This directory provides a permanent history of development instructions and agent responses.

### 10.1 Directory Structure

Use a flat directory structure.

Required:

`prompts/README.md`

Prompt and response files must reside directly in `prompts/`.

Do not create:

- `prompts/requests/`
- `prompts/responses/`

### 10.2 Naming Convention

Use a task identifier and descriptive filename.

Examples:

`prompts/BS-001-project-initialization.md`

`prompts/BS-001-project-initialization.response.md`

Future tasks must follow the same convention.

### 10.3 Mandatory Prompt Requirement

Every future development prompt must contain an instruction equivalent to:

**"You must write a complete task response to `./prompts/` using the executed prompt's filename. Remove the final `.md` extension and replace it with `.response.md`. The response must document changes made, design decisions, validation performed, actual results, unresolved issues, and final task status. Creating this correctly named response file is mandatory."**

This requirement must also be recorded in:

- Root `AGENTS.md`.
- `prompts/README.md`.
- Relevant project agent skills.

### 10.4 Current Task

Save this initialization prompt as:

`prompts/BS-001-project-initialization.md`

Create the corresponding response at:

`prompts/BS-001-project-initialization.response.md`

If the exact original prompt text is unavailable to the agent, record that limitation and preserve the available task instructions accurately rather than claiming a verbatim copy.

---

## 11. Phase 8: Documentation Directory

Create:

`documentation/`

Include the following documents.

### 11.1 Architecture

`documentation/architecture.md`

Describe:

- Application architecture.
- Technology stack.
- Component responsibilities.
- Request processing.
- Barcode generation flow.
- Configuration.
- Runtime dependencies.
- Design decisions.

### 11.2 API Reference

`documentation/api-reference.md`

Describe:

- Available endpoints.
- HTTP methods.
- Required parameters.
- Optional parameters.
- Supported barcode formats.
- Output image formats.
- MIME types.
- HTTP response codes.
- Error handling.
- Working request examples.

### 11.3 User Guide

`documentation/user-guide.md`

Explain:

- What the service does.
- How to request barcode images.
- How to select supported formats.
- How to configure image output.
- How to interpret errors.
- Practical usage examples.

### 11.4 Integration Guide

`documentation/integration-guide.md`

Document integration with:

- Web applications.
- Backend applications.
- HTML image elements.
- Reporting systems.
- Other HTTP clients.

Include practical examples for supported integration patterns.

Pay particular attention to compatibility with reporting applications that consume barcode images through HTTP URLs.

Do not claim a particular reporting product has been tested unless validation was performed.

### 11.5 Deployment Guide

`documentation/deployment-guide.md`

Include:

- Prerequisites.
- Local deployment.
- Docker image build.
- Docker Compose deployment.
- Environment variables.
- Port configuration.
- Health verification.
- Upgrade procedures.
- Rollback considerations.
- Troubleshooting.

### 11.6 Management Guide

`documentation/management-guide.md`

Include:

- Starting and stopping the service.
- Restart procedures.
- Viewing logs.
- Health monitoring.
- Configuration management.
- Container maintenance.
- Image updates.
- Operational troubleshooting.
- Resource considerations.
- Security considerations.

### 11.7 Legacy Review

`documentation/legacy-implementation-review.md`

Preserve the findings from Phase 1.

### 11.8 Documentation Quality

All documentation must reflect the implemented application.

Avoid generic boilerplate that does not describe actual behavior.

---

## 12. Phase 9: Project Skills

Create:

`skills/`

This directory contains reusable project-specific skills for coding agents.

Do not confuse project skills with runtime application dependencies.

Inspect the actual project before determining which skills are justified.

### 12.1 Candidate Skills

Potential skills include:

**Barcode Development Skill**

Responsibilities:

- Understanding supported barcode symbologies.
- Extending barcode functionality.
- Maintaining input validation.
- Maintaining image output compatibility.
- Testing barcode generation.

**API Maintenance Skill**

Responsibilities:

- Maintaining HTTP endpoints.
- Preserving integration contracts.
- Updating API documentation.
- Testing request and response behavior.

**Docker Deployment Skill**

Responsibilities:

- Building container images.
- Validating Docker Compose configuration.
- Testing container health.
- Maintaining deployment documentation.

**Documentation Maintenance Skill**

Responsibilities:

- Updating project documentation.
- Maintaining prompt and response records.
- Checking documentation consistency.

These are candidate skills, not mandatory separate implementations.

Avoid creating redundant or unnecessary skills.

### 12.2 Skill Requirements

Where skills are created:

- Use the established agent skill format.
- Give each skill a clear purpose.
- Include a `SKILL.md` entry point.
- Define when the skill should be used.
- Keep instructions specific to this project.
- Avoid duplicating the entire `AGENTS.md`.
- Respect the mandatory prompt response naming convention.

Create:

`skills/README.md`

Document the available skills and their intended usage.

---

## 13. Phase 10: Automated Testing

Implement tests appropriate to the selected technology.

### 13.1 Barcode Generation

At minimum, cover:

- Valid barcode generation.
- Supported symbologies.
- Invalid barcode values.
- Missing required parameters.
- Unsupported formats.
- Output image validity.
- Image content types.
- Boundary conditions.

### 13.2 API

Cover:

- Successful HTTP requests.
- Invalid requests.
- Error responses.
- Health endpoints.
- Existing API compatibility.

### 13.3 Application

Cover:

- Configuration handling.
- Startup behavior.
- Exception handling.
- Concurrent request handling where appropriate.

### 13.4 Docker

Where supported:

- Image build.
- Container startup.
- Health checks.
- Barcode image retrieval.

### 13.5 Validation Quality

Tests must verify actual generated images rather than relying exclusively on HTTP status codes.

Where practical, verify that generated barcode images are decodable and contain the expected value.

Distinguish image-generation validation from barcode-decoding validation in the results.

---

## 14. Phase 11: Quality and Security

Apply proportionate safeguards appropriate for an HTTP image-generation service.

Include:

- Request parameter validation.
- Reasonable input size limits.
- Reasonable image dimension limits.
- Controlled resource consumption.
- Safe error handling.
- Structured or consistent logging.
- No embedded credentials.
- Non-root Docker execution.
- Appropriate dependency management.

Avoid unnecessary enterprise infrastructure.

Do not introduce authentication, databases, message queues, distributed caching, or orchestration platforms without an identified requirement.

If the service is intended for internal network use, document the assumed network trust boundary.

Do not assume that an internal deployment is automatically secure.

---

## 15. Phase 12: Final Validation

Before declaring the task complete:

1. Confirm that `./IMPORT` remains unchanged.
2. Confirm that the new application starts.
3. Confirm that existing supported barcode formats work.
4. Confirm that the API returns valid barcode images.
5. Run automated tests.
6. Validate Docker configuration.
7. Build and run the Docker container where possible.
8. Confirm the health endpoint works.
9. Confirm the README matches the implementation.
10. Confirm the documentation files exist and are accurate.
11. Confirm `AGENTS.md` includes mandatory response-record requirements.
12. Confirm project skills are valid and documented.
13. Confirm the initialization response file exists.
14. Confirm the response filename follows the exact naming convention.
15. Confirm the response file resides directly in `./prompts/`.

If any validation cannot be completed, report the exact limitation.

Do not conceal partial failures.

---

## 16. Final Deliverables

The completed repository should contain the following.

### Application

- Functional barcode image service.
- Appropriate source structure.
- Dependency management.
- Application configuration.

### Deployment

- Dockerfile.
- Docker Compose configuration.
- Docker ignore configuration.
- Health check.

### Project Management

- README.md.
- AGENTS.md.
- Git ignore configuration.

### Documentation

- Architecture.
- API reference.
- User guide.
- Integration guide.
- Deployment guide.
- Management guide.
- Legacy implementation review.

### Agent Infrastructure

- Flat `prompts/` directory.
- Prompt files.
- Corresponding `.response.md` files.
- Project skills.
- Skills documentation.

### Validation

- Automated tests.
- Recorded test results.
- Docker validation results where available.

---

## 17. Final Response Requirements

Write the final task report to:

`prompts/BS-001-project-initialization.response.md`

Use the following structure:

### 17.1 Task Status

- COMPLETE
- PARTIALLY COMPLETE
- FAILED
- BLOCKED

### 17.2 Original Implementation Findings

- Language and framework.
- Existing functionality.
- Reusable components.
- Identified limitations.

### 17.3 New Project Architecture

- Selected technologies.
- Application structure.
- Important design decisions.

### 17.4 Files Created

List all files created.

### 17.5 Files Modified

List all files modified.

### 17.6 Barcode Functionality

- Supported formats.
- API endpoints.
- Output formats.
- Compatibility considerations.

### 17.7 Docker Deployment

- Configuration.
- Build results.
- Runtime results.
- Health check results.

### 17.8 Testing

- Tests executed.
- Passed.
- Failed.
- Not executed.
- Reasons for limitations.

### 17.9 Documentation

- Files created.
- Documentation coverage.

### 17.10 Project Skills

- Skills created.
- Intended usage.

### 17.11 Outstanding Issues

Document unresolved problems and blockers.

### 17.12 Recommended Next Steps

Identify practical follow-up work.

The response must distinguish verified outcomes from assumptions and recommendations.

---

## 18. Execution Instructions

Proceed with the complete project initialization.

Execute the phases in order:

1. Inspect the existing implementation.
2. Document findings.
3. Select the appropriate architecture.
4. Initialize the new application.
5. Implement or migrate barcode functionality.
6. Configure Docker deployment.
7. Create README and AGENTS instructions.
8. Establish the flat prompt and response system.
9. Create documentation.
10. Create justified project skills.
11. Implement tests.
12. Execute available validation.
13. Write the final task response.

Do not stop after producing an implementation proposal.

You are authorized to implement the new project within the boundaries described above.

If an issue prevents one component from being completed, document that issue and continue with independent work wherever practical.

### Mandatory Final Verification

Before finishing, verify that:

- `prompts/BS-001-project-initialization.md` exists.
- `prompts/BS-001-project-initialization.response.md` exists.
- Both files reside directly inside `./prompts/`.
- The response filename was created by replacing the prompt's final `.md` extension with `.response.md`.
- No separate prompt request or response directories were introduced.
- The response contains actual implementation and validation results.

**The task is complete only when the new project has been created, available validation has been performed, and the correctly named response file has been written to `./prompts/`.**