# Contributing to Nextlun

Thank you for your interest in contributing to Nextlun! We welcome contributions of all forms, including bug fixes, feature requests, documentation improvements, and feedback.

By participating in this project, you agree to abide by our [Code of Conduct](CODE_OF_CONDUCT.md).

## Getting Started

### Prerequisites

- **Python 3.10+** (For desktop GUI, recorder, and audio subsystems)
- **Node.js 18+ & npm/pnpm** (For browser extension)
- **FFmpeg** installed and added to your system's PATH.

### Installation

1. Fork and clone the repository:
   ```bash
   git clone https://github.com/your-username/nextlun.git
   cd nextlun
   ```

2. Set up the Desktop app virtual environment:
   ```bash
   cd apps/desktop
   python -m venv .venv
   # On Windows:
   .venv\Scripts\activate
   # On macOS/Linux:
   source .venv/bin/activate
   pip install -r requirements.txt
   ```

3. Set up the Extension dev environment:
   ```bash
   cd ../extension
   npm install
   ```

## Development Workflow

### Coding Standards

We enforce strict coding styles to keep the codebase clean:

- **Python**: Formatted using `black` and linted using `ruff`. Run `ruff check .` before committing.
- **JavaScript/TypeScript**: Formatted with `prettier` and linted with `eslint`.

### Commit Message Guidelines

We follow the [Conventional Commits](https://www.conventionalcommits.org/) specification:

```
<type>(<scope>): <description>

[optional body]

[optional footer(s)]
```

**Allowed Types:**
- `feat`: A new feature
- `fix`: A bug fix
- `docs`: Documentation-only changes
- `style`: Changes that do not affect the meaning of the code (white-space, formatting, missing semi-colons, etc.)
- `refactor`: A code change that neither fixes a bug nor adds a feature
- `perf`: A code change that improves performance
- `test`: Adding missing tests or correcting existing tests
- `build`: Changes that affect the build system or external dependencies
- `ci`: Changes to CI configuration files and scripts
- `chore`: Other changes that don't modify src or test files

### Pull Request Process

1. Create a branch from `main`: `git checkout -b feat/your-feature-name`.
2. Implement your changes, adhering to tests and style guidelines.
3. Commit using conventional commit format.
4. Push to your fork and submit a Pull Request to the `main` branch.
5. Ensure all CI checks pass. Your PR will be reviewed by maintainers.

## Questions & Support

If you have questions, please open an issue in this repository or reach out via **support@nextlun.org**.
