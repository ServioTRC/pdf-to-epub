# Proyecto pdf2epub: reglas para cualquier agente en este espacio de trabajo

- **Qué es:** CLI en Python que convierte PDFs a EPUB 3. El modo fijo sirve para cómics y arte; el fluido, para libros de texto. Los lectores de destino son Calibre 4.23 y un Kindle Paperwhite de 13.ª generación.
- **Plan completo:** `.kiro/specs/pdf-to-epub/`. Empieza por `handoff.md`, que explica el contexto, el estado y cómo trabajar. `design.md` es la referencia obligatoria para implementar.
- **Idioma:** con el usuario, en español. En el código, identificadores en inglés y docstrings, comentarios y mensajes al usuario en español.
- **Entorno:** WSL2 con Ubuntu 24.04.
  - Ejecuta todo con `uv run ...` desde la raíz del proyecto.
  - `.venv` es un enlace a `~/.venvs/pdf-to-epub`. No uses `pip` ni crees otros entornos.
- **`Halo/`:** son los PDFs de muestra del usuario (unos 10 GB).
  - No los modifiques ni los añadas a git.
  - Léelos solo en las pruebas marcadas `samples` o cuando lo haga el coordinador.
- **Carpetas de resultados:** `pruebas/` y `salida/` no se versionan. No borres lo que contienen.
- **Implementadores de tareas:**
  - no hagáis commits;
  - no editéis `.kiro/` ni archivos de otras tareas;
  - informad de cualquier desviación del diseño en lugar de cambiarlo.
- **Acciones difíciles de deshacer:** pide confirmación al usuario antes de cualquiera fuera del repositorio.
