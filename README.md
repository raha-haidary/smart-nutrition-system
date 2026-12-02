# FitFuel AI — Smart Nutrition & Meal Planning System

An AI-assisted nutrition planning backend prototype developed with Python and FastAPI to generate customized meal plans based on individual body metrics, fitness goals, and coach-defined food databases.

## Features
- **Biometric Calculations:** Calculates BMR and TDEE using the Mifflin-St Jeor formula to determine target calories, protein, fats, and carbs.
- **Safety Screening:** Includes screening logic to detect risk factors (e.g., medical conditions, medications) before generating plans.
- **Client Management:** SQLite-backed endpoints for registering, listing, and tracking client profiles and plans.
- **AI-Powered Meal Generation:** Integrates LLM prompting to generate structured, portioned meal plans (in grams) with substitution options.

## Tech Stack
- **Framework:** FastAPI, Pydantic
- **Language:** Python
- **Database:** SQLite
- **AI Integration:** OpenAI API compatible client

## Getting Started
1. Install dependencies: `pip install fastapi uvicorn pydantic openai python-dotenv`
2. Set your environment variables in a `.env` file (`AI_BASE_URL`, `GAPGPT_API_KEY` or `OPENAI_API_KEY`).
3. Run the application:
```bash
   uvicorn main:app --reload
   
