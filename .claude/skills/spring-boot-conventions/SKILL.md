---
name: spring-boot-conventions
description: Coding conventions for Java Spring Boot REST services built by this pipeline - project layout, layering, validation, error responses, persistence, configuration and secrets. Use whenever writing or changing Java/Spring Boot code in the build stage.
---

# Spring Boot conventions

## Layout (Maven)
```
pom.xml
src/main/java/<base package>/
  <Feature>Application.java
  api/        controllers + request/response DTOs (records)
  domain/     entities and domain logic
  service/    use-case logic, transactions
  repository/ Spring Data interfaces
  error/      @RestControllerAdvice + error DTO
src/main/resources/application.properties
src/test/java/<base package>/...
```
Base package: `com.example.<projectname>` unless `project.json` says otherwise.

## Rules
- Constructor injection only; no field `@Autowired`.
- Controllers are thin: validate the input, call a service, map to a response DTO. Never return entities directly.
- Validate request DTOs with Jakarta Bean Validation (`@NotBlank`, `@Size`, …) and `@Valid`.
- One `@RestControllerAdvice` returns errors as JSON: `{"status": 400, "errors": {"field": "message"}}` for validation, `{"status": 404, "message": "..."}` for missing resources.
- Persistence: Spring Data JPA with H2 in-memory for local and tests, unless the spec says otherwise.
- Configuration in `application.properties`. Secrets only as `${ENV_VAR}` placeholders; never literal values (the security hook blocks them anyway).
- Use `java.time` types; store times in UTC.
- No `System.out.println`; use SLF4J (`LoggerFactory.getLogger`). Never log request bodies that may contain personal data.

## Build and run
- Build: `mvn -q -DskipTests package` (through `run_check.py`; the hook requires it).
- Test: `mvn -q test`.
- Dependencies: `spring-boot-starter-web`, `spring-boot-starter-validation`, `spring-boot-starter-data-jpa`, `h2` (runtime), `spring-boot-starter-test` (test). Add others only if the spec needs them, and say why in dev-notes.md.
