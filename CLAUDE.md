# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

This is an AI-powered meal planner that integrates with Google Sheets and Google Docs to:
- Generate personalized weekly meal plans using AI
- Parse recipes from URLs using AI ingredient extraction
- Create consolidated shopping lists with interactive checkboxes in Google Docs
- Track meal history to prevent repetition and provide recommendations

## Common Development Commands

### Setup and Installation
```bash
# Install dependencies with uv
uv sync

# Validate setup (must be run after configuration)
python main.py validate
```

### Main Application Commands
```bash
# Generate a basic meal plan
python main.py plan

# Generate meal plan with custom prompt
python main.py plan "Vegetarian week except Friday dinner"
python main.py plan "I want roast pork for 8 people Sunday lunch"

# Add recipe from URL (AI parses ingredients)
python main.py add-recipe https://example.com/recipe-url

# View meal history and recommendations
python main.py history
```

### Environment Configuration
- Copy `.env.example` to `.env` and configure required values
- Required: `RECIPE_SHEET_ID`, `SHOPPING_FOLDER_ID`, and either `OPENAI_API_KEY` or `ANTHROPIC_API_KEY`
- Place Google API credentials in `credentials.json` in project root

## High-Level Architecture

### Core Components
1. **Main App (`main.py`)**: CLI interface and orchestration
2. **Configuration (`src/config.py`)**: Environment-based configuration management
3. **Google API Client (`src/google_api.py`)**: Handles all Google Sheets/Docs operations
4. **Meal Planner (`src/meal_planner.py`)**: AI-powered meal planning with sophisticated prompt understanding
5. **Recipe Parser (`src/recipe_parser.py`)**: AI-based ingredient extraction from recipe URLs
6. **Shopping List Generator (`src/shopping_list.py`)**: Consolidates ingredients and creates Google Docs
7. **Meal History Manager (`src/meal_history.py`)**: Tracks meals and provides recommendations

### Data Flow
1. Recipes stored in Google Sheets "Recipe Master" tab with cached ingredients
2. Meal history tracked in "Meal History" tab with cooldown periods
3. Family preferences stored in "Family Preferences" tab
4. AI generates meal plans considering history, preferences, and custom prompts
5. Shopping lists created as Google Docs with interactive checkboxes in specified Drive folder

### Google Sheets Schema
**Recipe Master**: `recipe_id | name | url | cuisine_type | meal_type | prep_time | cook_time | servings | dietary_tags | difficulty | family_rating | last_made | times_made | notes | ingredients_cached`

**Meal History**: `date | meal_type | recipe_id | recipe_name | family_feedback | notes`

**Family Preferences**: `preference_type | value | priority | notes`

### AI Integration Points
- **Meal Planning**: Uses AI to understand complex natural language prompts and generate contextual meal plans
- **Recipe Parsing**: AI extracts all recipe metadata (name, cuisine, difficulty, prep/cook times, servings, dietary tags, ingredients) from recipe webpage text and automatically saves to Google Sheets
- **Prompt Analysis**: AI interprets user requests for serving size overrides, dietary constraints, ingredient usage, etc.

### Key Dependencies
- Google API libraries for Sheets/Docs/Drive integration
- OpenAI API for AI-powered planning and parsing
- BeautifulSoup for web scraping recipe content
- Pandas for data manipulation
- UV for dependency management

## Important Implementation Notes

### Meal Planning Logic
- Cooldown periods prevent recipe repetition (configurable via `COOLDOWN_WEEKS`)
- AI can override cooldowns when explicitly requested in prompts
- Supports flexible meal schedules via environment variables (`MONDAY_MEALS`, etc.)
- Handles variable serving sizes and special dietary requests

### Recipe Management
- AI automatically extracts all Recipe Master metadata fields from URLs
- Generates unique recipe IDs based on name and URL hash
- Automatically saves complete recipe data to Google Sheets
- Ingredients are cached as JSON to avoid re-parsing
- AI parsing handles various recipe website formats and dietary tag identification

### Error Handling
- Graceful degradation when Google APIs are unavailable
- Validation commands check all required configuration
- Comprehensive error messages for common setup issues

## Configuration Management
All configuration is environment-based through `.env` file. Critical settings include Google API credentials path, sheet/folder IDs, AI API keys, family size, and meal schedule preferences. The `Config` class validates required settings on startup.