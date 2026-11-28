"""Service layer: thin, framework-free entry points over the existing domain
modules. The FastAPI app (and any future caller) goes through here, so no
business rule is reimplemented in the HTTP layer. Every function takes
explicit DB paths via `Settings` - nothing reads module-level globals - which
keeps them testable against temporary SQLite files."""
