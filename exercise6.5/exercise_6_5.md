# GEN AI Upskilling Training

This document describes a hands-on exercise designed to help participants get familiar with a Langgraph Agent and memory implementation.

## Objective

The main objective of this exercise is to:

Get familiar with concepts such as:

- LangGraph Workflow
- Memory Implementation
- InMemorySaver
- Thread id
- Interruptions

---

## Exercise Description

The goal of this exercise is to include short-term memory to the existing Langgrap Workflow. 

The workflow must be able to:

- Understand a user's request
- Decide whether a tool is required
- Select the appropriate tool
- Route to the right tool
- Construct a final response that makes sense according to user's query and tool response.
- Answer follow up questions 
  i.e: Who has more certifications - A: Jane Doe has 4 certifications - Follow up: List her certifications- A: 1. Mstf, 2. SQL, etc.,

The idea is that the workflow is context-aware and can re-use information from context to answer. Also, the workflow must be able to remember the past conversation and check if the question can be answered with context or need tool calling.


### Step 1

* Research about Memory in LangGraph
* Implement memory to the existing workflow

#### Step 1 implementation notes

Exercise 6 now uses LangGraph's `InMemorySaver` checkpointer and a `thread_id` for
each interactive CLI or GUI-worker session. User messages and assistant replies are
saved in the graph's `messages` state with LangGraph's `add_messages` reducer.
Invocations with the same thread ID share this short-term conversation history;
different IDs have separate histories.

`InMemorySaver` stores checkpoints only in the running Python process. The history
is lost when that process exits; durable storage is a later option. In this first
step the history is checkpointed, but the routing and answer nodes still use the
current question only. Updating those prompts to use previous turns is follow-up
work for Step 2.

Research: [LangGraph memory](https://docs.langchain.com/oss/python/langgraph/add-memory)
and [LangChain memory concepts](https://docs.langchain.com/oss/python/concepts/memory).


### Step 2

You may need to update your existing workflow, nodes, LLM calls etc., 
Double check your current nodes still work after updating your workflow.

#### Step 2 implementation notes

The workflow now has a follow-up resolver before the existing database/RAG router.
On the first turn it passes the question through without an extra model call. On
later turns it reads recent messages from the same thread and asks the LLM to choose
one of two paths:

- `ANSWER`: answer directly using facts already present in the conversation.
- `QUERY`: rewrite the follow-up as a standalone question, then continue through the
  existing database-versus-knowledge-base router.

If the resolver returns neither format, the workflow stops with an instruction to
rephrase rather than running a guessed query. The database, router, and RAG nodes use
the resolved question. The database response formatter also receives the original
follow-up so it can word its answer naturally.

The follow-up resolver tests cover database-entity carryover, answering from a prior
message, avoiding an extra model call on the first turn, and rejecting malformed
resolver output. A live test confirmed that after asking who has the most open
tickets, "And what are those ticket numbers?" resolves to Luis Ramirez and returns
INC-1003 and INC-1008 from the mock database.


## Important Notes

The Workflow must not invoke tools unnecessarily.
workflow must respond in natural language to the user.

## Pre-requisites

- Basic programming knowledge (Python, .NET, or similar)
- An active API key or access to at least one LLM provider
- A local development environment set up (VS Code)
- Completion of previous exercises is recommended

---

## Acceptance Criteria

✅ A LangGraph Workflow implementation

✅ Memory implemented to the workflow

✅ Natural language responses

✅ Valid responses / no Hallucinations

## Stack to Use


### Libraries / Frameworks

- OpenAI SDK
- LangChain
- LangGraph
- Semantic Kernel
- Any equivalent GenAI SDK

### Languages

- Python

---

## Evaluation

The solution will be evaluated in the following way:

#### Example 1

USER_QUERY: HOW MANY CERTIFICATIONS DOES JANE DOE HAS?

*ASSISTANT: JANE DOE HAS 4 CERTIFICATIONS*

USER_QUERY: LIST THEM

*ASSISTANT: HERE IS A LIST OF JANE CERTIFICATIONS...*


#### Example 2

USER_QUERY: HOW CAN I INSTALL MY PRINTER?

*ASSISTANT: HERE ARE THE STEPS FOR INSTALLING A PRINTER...*

USER_QUERY: Explain step 2 please.

*ASSISTANT: STEP 2 Says that....*

---

## References
* https://docs.langchain.com/oss/python/concepts/memory
* https://docs.langchain.com/oss/python/langgraph/add-memory
* https://docs.langchain.com/oss/python/langchain/long-term-memory
* https://sangeethasaravanan.medium.com/langgraph-memory-management-add-context-awareness-to-llm-workflows-16ff71f13d10
* https://docs.langchain.com/oss/python/langgraph/interrupts

### IMPORTANT NOTE

**The UI for the review must be chatbot type, like whatsApp or any other chat UI. The history of the conversation must be displayed, not the intermediate steps or sql queries.**