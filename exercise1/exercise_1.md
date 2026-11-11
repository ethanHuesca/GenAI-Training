## GEN AI Upskilling Training
This document describes a hands-on introductory exercise designed to help participants get familiar with the fundamentals of Generative AI by interacting directly with a Large Language Model (LLM).
The exercise focuses on creating a simple yet complete flow: instantiating an LLM, designing an effective prompt, and enforcing a structured JSON response.

### Objective
The main objective of this exercise is to:

Understand how to instantiate and interact with a Large Language Model (LLM).
Practice basic prompt engineering techniques.
- Zero shot
- Few shot
- Chain of thought

Learn how to enforce structured outputs (JSON) from an LLM.
Get hands-on experience using popular GenAI libraries and providers.

By the end of this exercise, participants should feel comfortable making a basic LLM call and controlling the format of the response.
### Exercise Description
You will implement a simple GenAI application that performs text summarization using an LLM.
The exercise consists of the following steps:

1. Create an LLM instance
Instantiate an LLM using any of the following providers or libraries:

  * Azure OpenAI
  * langchain-openai
  * Groq
  * langchain-groq
  * Any other equivalent GenAI library

Perform a simple call to validate that the model is working correctly.


2. Design an efficient prompt
Create a prompt that:

   * Accepts free text input from the user
   * Instructs the LLM to generate a summary of the provided text
   * Clearly defines the expected output structure



3. Enforce JSON output
The response from the LLM must always be returned as valid JSON, regardless of the input text.
Example (illustrative only):

```
{
  "summary": "Short summary of the input text"
}
```

#### Pre-requisites
Before starting the exercise, you should have:

  * Basic programming knowledge (Python, .NET, or similar)
  * An active API key or access to at least one LLM provider
  * A local development environment set up (vs code)
  

### Acceptance Criteria
The exercise will be considered complete when:

✅ An LLM instance is successfully created and called

✅ The application accepts text input from the user

✅ The LLM generates a summary of the input text

✅ The response is always returned in valid JSON format


### Stack to use
You are free to choose the tools and libraries you prefer. Examples include (but are not limited to):


* LLM Providers
    * Azure OpenAI
    * Groq

* Libraries / Frameworks

    * LangChain
    * OpenAI SDK
    * Any equivalent GenAI SDK

* Languages

    * Python

### Evaluation
The solution will be evaluated based on:

Prompt clarity and effectiveness
Implementation of prompting techines (few-zero shot, chain of thought etc.,)
Proper use of the selected LLM and library
Correct handling of user input
Enforcement of structured (JSON) output
Output should be a valid json reusable object