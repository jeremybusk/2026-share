# Anti-Patterns in Software Development

An **anti-pattern** in software development is a commonly used solution to a recurring problem that appears effective initially but ultimately creates more problems than it solves.

Anti-patterns often introduce technical debt, maintenance complexity, performance issues, or security risks.

## Common Software Development Anti-Patterns

| Anti-pattern | Description | Better approach |
|---|---|---|
| **God Object** | One class handles too many responsibilities | Single Responsibility Principle |
| **Spaghetti Code** | Tangled logic that's difficult to follow | Modular, structured code |
| **Copy-Paste Programming** | Duplicating logic throughout an application | Reusable functions and components |
| **Golden Hammer** | Using the same technology for every problem | Select tools based on requirements |
| **Premature Optimization** | Optimizing before identifying bottlenecks | Profile and measure first |
| **Overengineering** | Building unnecessary complexity for hypothetical requirements | KISS and YAGNI |
| **Big Ball of Mud** | Application without clear architectural boundaries | Defined modules and interfaces |
| **Distributed Monolith** | Microservices that must be deployed together | Independently deployable services |
| **Dependency Hell** | Conflicting or excessively coupled dependencies | Dependency management and automated testing |
| **Cargo Cult Programming** | Following practices without understanding why | Evidence-based engineering |
| **Shotgun Surgery** | A small change requires modifying many unrelated files | Improve cohesion and encapsulation |
| **Reinventing the Wheel** | Rebuilding existing, proven solutions unnecessarily | Reuse mature libraries and tools |

## Example in Modern Application Development

Suppose you're upgrading a React 17 application to React 19.

### Anti-Pattern

- Upgrade every dependency to latest simultaneously.
- Delete the lockfile without evaluating the impact.
- Force dependency installation.
- Disable failing lint rules and tests.
- Deploy because the application builds.

### Better Pattern

- Establish baseline tests.
- Identify compatibility requirements.
- Upgrade related dependencies in logical groups.
- Apply automated codemods.
- Validate builds, tests, security and runtime behavior.
- Commit changes incrementally.

## AI and Agentic Coding Anti-Patterns

These are increasingly relevant to software modernization work.

| Anti-pattern | Description |
|---|---|
| **Blind AI acceptance** | Accepting generated code without validation |
| **Unbounded agent autonomy** | Giving agents unrestricted access without appropriate controls |
| **Prompt duplication** | Repeating enterprise instructions instead of maintaining shared skills |
| **Context overload** | Supplying unnecessary context that distracts the model |
| **Test manipulation** | Changing tests simply to make generated code pass |
| **Excessive agent orchestration** | Using multiple agents for work a deterministic script could handle |
| **AI-first automation** | Using an LLM for predictable operations that conventional automation handles reliably |

## Pattern vs. Anti-Pattern vs. Code Smell

| Term | Meaning |
|---|---|
| **Design pattern** | A proven, reusable solution to a recurring problem |
| **Anti-pattern** | A recurring solution with predictable negative consequences |
| **Code smell** | An indication that a deeper design problem may exist |
| **Technical debt** | The future cost of design or implementation decisions |

## Rule of Thumb

> If a solution repeatedly makes the immediate task easier while making
> future changes harder, more expensive, or riskier, it's worth
> investigating as an anti-pattern.
