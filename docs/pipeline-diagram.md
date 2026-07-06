# AI Fix Bugs — Pipeline Diagram

## High-Level Architecture

```mermaid
graph TB
    subgraph External Services
        SLACK[Slack<br/>Socket Mode]
        JIRA[Jira<br/>REST API]
        SENTRY[Sentry<br/>self-hosted]
        GITHUB[GitHub<br/>your-org]
    end

    subgraph ai-fix-bugs
        BOT[Slack Bot<br/>slack/bot.py]
        ORCH[Orchestrator<br/>pipeline/orchestrator.py]
        QUEUE[Fix Queue<br/>pipeline/queue.py]

        subgraph Services
            JIRA_SVC[Jira Service<br/>services/jira.py]
            SENTRY_SVC[Sentry Service<br/>services/sentry.py]
            REPO_RES[Repo Resolver<br/>services/repo_resolver.py]
            CLAUDE[Claude Code CLI<br/>services/claude_code.py]
            GIT_SVC[Git Service<br/>services/git.py]
            REPORTS[Report Manager<br/>services/reports.py]
        end

        subgraph Config
            APP_CFG[AppConfig<br/>config/__init__.py]
            REPOS_CFG[repos.yaml<br/>21 repos]
            BRANCHES_CFG[branches.yaml<br/>version → branch]
        end
    end

    subgraph Local Filesystem
        REPOS[Local Repo Clones<br/>~/work/Acme/*]
    end

    SLACK -->|events| BOT
    BOT -->|Jira URL detected| ORCH
    ORCH --> JIRA_SVC -->|httpx| JIRA
    ORCH --> SENTRY_SVC --> SENTRY
    ORCH --> REPO_RES --> REPOS_CFG
    ORCH --> CLAUDE -->|CLI subprocess| REPOS
    ORCH --> GIT_SVC -->|git, gh CLI| REPOS
    GIT_SVC -->|gh pr create| GITHUB
    ORCH --> REPORTS
    ORCH --> QUEUE
    ORCH -->|replies, files| SLACK
```

## Pipeline Flow (step-by-step)

```mermaid
flowchart TD
    START([Slack message with Jira URL]) --> PARSE[Parse Jira URL<br/>extract ticket key]
    PARSE --> FETCH_JIRA[Fetch Jira ticket<br/>via REST API]
    FETCH_JIRA --> CHECK_BE{Is Backend?<br/>title ends with<br/>'Back-End'}

    CHECK_BE -->|No| SKIP_FE[⏭ Skip<br/>not backend]
    CHECK_BE -->|Yes| DUP{Already<br/>processing?}

    DUP -->|Yes| SKIP_DUP[⚠ Already in progress]
    DUP -->|No| REACT_EYES[👀 React: eyes]

    REACT_EYES --> RESOLVE_REPO[Resolve repository<br/>Sentry project → repos.yaml<br/>→ keyword match]
    RESOLVE_REPO --> REPO_FOUND{Repo<br/>found?}

    REPO_FOUND -->|No| ASK_REPO[Ask in Slack thread<br/>list available repos]
    ASK_REPO --> WAIT_REPO[Wait for reply]
    WAIT_REPO --> REPO_FOUND2{Valid repo<br/>selected?}
    REPO_FOUND2 -->|No| CANCEL[⚠ Cancel]
    REPO_FOUND2 -->|Yes| RESOLVE_BRANCH

    REPO_FOUND -->|Yes| RESOLVE_BRANCH[Resolve base branch<br/>fix version → branches.yaml]
    RESOLVE_BRANCH --> BRANCH_FOUND{Branch<br/>resolved?}

    BRANCH_FOUND -->|No| ASK_BRANCH[Ask in Slack thread]
    ASK_BRANCH --> WAIT_BRANCH[Wait for reply]
    WAIT_BRANCH --> FETCH_SENTRY
    BRANCH_FOUND -->|Yes| FETCH_SENTRY

    FETCH_SENTRY[Fetch Sentry details<br/>stack trace, events] --> DIAGNOSE

    DIAGNOSE[🔍 Claude Code CLI<br/>read-only diagnosis<br/>timeout: 10 min] --> REACT_MAG[🔎 React: mag]

    REACT_MAG --> POST_DIAG[Post short diagnostic<br/>root cause + risk]
    POST_DIAG --> UPLOAD_REPORT[Upload full report<br/>as file attachment]
    UPLOAD_REPORT --> WAIT_APPROVAL[Wait for manager reply]

    WAIT_APPROVAL --> PARSE_REPLY{Reply:<br/>fix or skip?}
    PARSE_REPLY -->|Not recognized| RETRY{Retries<br/>left?}
    RETRY -->|Yes| RE_ASK[Re-ask: fix or skip?] --> WAIT_APPROVAL
    RETRY -->|No| SKIPPED

    PARSE_REPLY -->|Skip| SKIPPED[❌ React: x<br/>skipped]
    PARSE_REPLY -->|Fix| REACT_WRENCH[🔧 React: wrench]

    REACT_WRENCH --> ENQUEUE[Enqueue fix<br/>per-repo lock]
    ENQUEUE --> PREP_BRANCH[Prepare branch<br/>git checkout -b]
    PREP_BRANCH --> FIX[🔧 Claude Code CLI<br/>edit mode fix<br/>timeout: 15 min]
    FIX --> VERIFY[Verify fix<br/>lint + type-check]
    VERIFY --> COMMIT[git commit & push]

    COMMIT --> CHANGES{Has<br/>changes?}
    CHANGES -->|No| NO_CHANGES[⚠ No changes<br/>manual investigation needed]
    CHANGES -->|Yes| CREATE_PR[gh pr create<br/>→ base branch]

    CREATE_PR --> DONE[✅ React: white_check_mark<br/>Post PR link<br/>Upload fix summary]

    style START fill:#4a9eff,color:#fff
    style DONE fill:#2ea44f,color:#fff
    style SKIPPED fill:#6c757d,color:#fff
    style SKIP_FE fill:#6c757d,color:#fff
    style SKIP_DUP fill:#f0ad4e,color:#fff
    style CANCEL fill:#dc3545,color:#fff
    style NO_CHANGES fill:#f0ad4e,color:#fff
    style DIAGNOSE fill:#7c3aed,color:#fff
    style FIX fill:#7c3aed,color:#fff
```

## Emoji Reactions Timeline

```mermaid
gantt
    title Slack Emoji Reactions During Pipeline
    dateFormat X
    axisFormat %s

    section Reactions
    👀 eyes (processing started)    :active, 0, 3
    🔎 mag (diagnosis complete)     :active, 3, 7
    🔧 wrench (fixing in progress)  :active, 7, 10
    ✅ done / ❌ skip / ⚠ error     :milestone, 10, 10
```

## Concurrency Model

```mermaid
graph LR
    subgraph Parallel
        T1[Thread: PROJ-111<br/>repo-A diagnosis]
        T2[Thread: PROJ-222<br/>repo-B diagnosis]
        T3[Thread: PROJ-333<br/>repo-A diagnosis]
    end

    subgraph "Fix Queue (per-repo lock)"
        Q1[repo-A queue]
        Q2[repo-B queue]
    end

    T1 -->|fix approved| Q1
    T3 -->|fix approved| Q1
    T2 -->|fix approved| Q2

    Q1 -->|sequential| FIX_A1[Fix PROJ-111]
    FIX_A1 -->|then| FIX_A2[Fix PROJ-333]
    Q2 -->|sequential| FIX_B1[Fix PROJ-222]
```
