# Rules-Checker

A **Discord moderation observability bot** designed to surface potential rule violations without taking automated action.

## Purpose

This system focuses on identifying messages that violate the following rules:

- Do not use personal attacks in any discussion  
- Do not post racist, sexist, homophobic, or transphobic comments or slurs  
- Do not post overly strong or graphic sexual language  
- Do not discuss politics, religion, or other sensitive topics  

### What it DOES
- Reads every message the bot can see
- Flags potentially problematic messages
- Sends alerts to a moderator channel
- Provides context for human review

### What it DOES NOT do
- Delete messages
- Warn users
- Ban or punish anyone
- Take automated moderation actions


## System Overview

Each message is evaluated through **three detection layers**:

## ⚙️ Detection Layers

| Layer            | Type            | Focus Areas                                   | How It Works                     | Example Triggers                          |
|------------------|-----------------|-----------------------------------------------|----------------------------------|-------------------------------------------|
| Manual Rules     | Deterministic   | Custom server rules (politics, religion, etc.)| Keywords + Regex (`rules.json`)  | Defined patterns in `rules.json`           |
| Detoxify         | AI (Toxicity)   | Personal attacks, insults, name-calling       | Toxicity classification model    | "You're a cuck", "You're a fuckface", "Shut the fuck up" |
| Llama Guard 3    | AI (Safety)     | Hate speech, threats, explicit sexual content | Safety classification model      | "I hate gay people", "I'm going to kill you" |
---

- Detoxify runs locally through Torch 
- Llama-Guard-3 runs locally at the OLLAMA_URL (specific port: 11434)

## Final Decision Logic

| Result             | Meaning                              |
|------------------|--------------------------------------|
| `manual_suspicion` | Only manual rules triggered          |
| `ai_suspicion`     | One or both AI models triggered      |
| `both_suspicion`   | Manual + AI both triggered           |
| `clean`            | No system flagged the message        |

---

## 📡 Output Behavior

When a message is flagged:

- The bot sends a message to your **moderator channel**
- Includes:
  - User
  - Message content
  - Manual matches
  - AI results

---

## Setup

I created a quick file to download dependencies for you in a new environment (incase local dependencies are different): `setup/windows/setup.ps1`

These scripts:
- Install dependencies
- Set up environment
- Install models
- Ask for discord conmfiguraiton