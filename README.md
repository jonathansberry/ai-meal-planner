# AI-Powered Meal Planner

An intelligent meal planning system that uses AI to generate personalized weekly meal plans and creates consolidated shopping lists with interactive checkboxes in Google Docs.

## Features

- 🤖 **AI-Powered Planning**: Sophisticated meal planning with flexible prompt support
- 📊 **Google Sheets Integration**: Store recipes and track meal history in the cloud
- 🛒 **Smart Shopping Lists**: Auto-generated Google Docs with interactive checkboxes
- 🔄 **Recipe Management**: Parse ingredients from any recipe URL using AI
- 📈 **History Tracking**: Prevent repetition with configurable cooldown periods
- 🎯 **Flexible Requests**: Natural language prompts for custom meal planning

## Quick Start

1. **Install dependencies with uv**:
   ```bash
   uv sync
   ```

2. **Set up Google API credentials** (see [Google Setup](#google-api-setup) below)

3. **Configure environment**:
   ```bash
   cp .env.example .env
   # Edit .env with your settings
   ```

4. **Validate setup**:
   ```bash
   python main.py validate
   ```

5. **Generate your first meal plan**:
   ```bash
   python main.py plan
   ```

## Usage Examples

### Basic meal planning
```bash
# Generate standard weekly meal plan
python main.py plan

# Custom requests with natural language
python main.py plan "I want roast pork for 8 people Sunday lunch"
python main.py plan "Vegetarian week except Friday dinner"
python main.py plan "Easy meals this week, I'm working late Mon-Wed"
python main.py plan "Include that chicken tikka masala from 2 weeks ago"
python main.py plan "Use up leftover roast beef, plan kid-friendly meals"
```

### Recipe management
```bash
# Add recipe from URL (AI parses ingredients automatically)
python main.py add-recipe https://example.com/delicious-recipe

# View meal history and get recommendations
python main.py history
```

## Google API Setup

### 1. Create Google Cloud Project [DONE]

1. Go to [Google Cloud Console](https://console.cloud.google.com)
2. Create a new project or select existing one
3. Enable these APIs:
   - Google Sheets API
   - Google Docs API
   - Google Drive API

### 2. Create Service Account [DONE]

1. Go to "IAM & Admin" > "Service Accounts"
2. Click "Create Service Account"
3. Name it "meal-planner" and create
4. Generate JSON key and download as `credentials.json`
5. Place `credentials.json` in your project root

### 3. Create Google Sheets Database

Create a new Google Sheet with these tabs:

#### **Recipe Master** tab:
| recipe_id | name | url | cuisine_type | meal_type | prep_time | cook_time | servings | dietary_tags | difficulty | family_rating | last_made | times_made | notes | ingredients_cached |
|-----------|------|-----|--------------|-----------|-----------|-----------|----------|--------------|------------|---------------|-----------|------------|-------|-------------------|

#### **Meal History** tab:
| date | meal_type | recipe_id | recipe_name | family_feedback | notes |
|------|-----------|-----------|-------------|-----------------|-------|

#### **Family Preferences** tab:
| preference_type | value | priority | notes |
|-----------------|-------|----------|-------|
| dietary_restriction | vegetarian | high | Except Fridays |
| favorite_cuisine | Italian | medium | Pasta dishes |
| disliked_ingredient | Brussels sprouts | high | |

### 4. Create Shopping List Document

1. Create a new Google Doc for shopping lists (name it something like "Meal Planner Shopping Lists")
2. Copy the service account email from your JSON file
3. Share your Google Sheet with this email address (Editor permissions)
4. Share your shopping list Google Doc with this email address (Editor permissions)

### 5. Get IDs for Configuration

**Sheet ID**: From the URL `https://docs.google.com/spreadsheets/d/{SHEET_ID}/edit`
**Shopping Doc ID**: From the URL `https://docs.google.com/document/d/{DOC_ID}/edit`

## Configuration

Edit your `.env` file:

```env
# Google API Configuration
GOOGLE_CREDENTIALS_PATH=credentials.json
RECIPE_SHEET_ID=your_google_sheet_id
SHOPPING_DOC_ID=your_google_doc_id

# AI API Configuration (choose one)
OPENAI_API_KEY=sk-your-openai-key-here
# ANTHROPIC_API_KEY=sk-ant-your-anthropic-key-here

# Meal Planning Configuration
FAMILY_SIZE=4
COOLDOWN_WEEKS=3

# Meal Schedule (which meals to plan)
MONDAY_MEALS=dinner
TUESDAY_MEALS=dinner
WEDNESDAY_MEALS=dinner
THURSDAY_MEALS=dinner
FRIDAY_MEALS=dinner
SATURDAY_MEALS=lunch,dinner
SUNDAY_MEALS=lunch,dinner
```

## Meal Schedule Configuration

The system is flexible about which meals to plan. Examples:

```env
# Weekday dinners + weekend lunch & dinner (default)
MONDAY_MEALS=dinner
SATURDAY_MEALS=lunch,dinner
SUNDAY_MEALS=lunch,dinner

# All three meals every day
MONDAY_MEALS=breakfast,lunch,dinner
TUESDAY_MEALS=breakfast,lunch,dinner

# Just weekend meals
MONDAY_MEALS=
TUESDAY_MEALS=
SATURDAY_MEALS=breakfast,lunch,dinner
SUNDAY_MEALS=breakfast,lunch,dinner
```

## AI Prompt Examples

The AI understands sophisticated requests:

### Override cooldown periods:
- "Include that beef stew recipe from 2 weeks ago for Sunday dinner"
- "Plan meals but repeat the chicken tikka masala even though we had it recently"

### Special serving sizes:
- "I want roast pork and trimmings for 8 people for Sunday lunch"
- "Saturday dinner needs to serve 6, rest normal"

### Dietary constraints:
- "Vegetarian week except Friday dinner"
- "Plan kid-friendly meals, grandparents visiting"
- "No dairy this week except cheese for pizza Friday"

### Ingredient-based requests:
- "I have leftover roast chicken - plan meals that use it"
- "Plan meals using summer vegetables - tomatoes, zucchini, corn"
- "We have lots of ground beef to use up"

### Schedule considerations:
- "Easy weeknight meals, I'm working late Monday through Wednesday"
- "Plan impressive but not too difficult Sunday dinner for 8"
- "Prep-ahead meals, traveling Thursday-Friday"

### Cuisine preferences:
- "Include at least 2 Italian recipes this week"
- "No Asian food this week, stick to American and Mediterranean"
- "Mix of comfort food and healthy options"

## Project Structure

```
meal_planner/
├── main.py                 # Main application entry point
├── pyproject.toml         # uv dependencies and metadata
├── .env.example           # Environment configuration template
├── credentials.json       # Google API credentials (you create this)
├── src/
│   ├── __init__.py
│   ├── config.py          # Configuration management
│   ├── google_api.py      # Google Sheets/Docs integration
│   ├── meal_planner.py    # AI-powered meal planning logic
│   ├── recipe_parser.py   # AI recipe parsing from URLs
│   ├── shopping_list.py   # Shopping list generation
│   └── meal_history.py    # Meal history tracking and analysis
└── README.md
```

## How It Works

1. **Recipe Storage**: Recipes stored in Google Sheets with URLs and metadata
2. **AI Parsing**: When you add recipe URLs, AI extracts ingredients and details
3. **Smart Planning**: AI generates meal plans considering:
   - Cooldown periods (avoid repetition)
   - Family preferences and dietary restrictions
   - Your custom prompts and constraints
   - Serving size variations
   - Cooking difficulty vs. your schedule
4. **Shopping Lists**: Ingredients consolidated across recipes, organized by store section
5. **Interactive Docs**: Google Docs with real checkboxes you can tick while shopping
6. **History Tracking**: All planned meals logged to prevent repetition and track favorites

## Troubleshooting

### "No recipes found in database"
- Make sure you've added recipes to your Google Sheet
- Verify the RECIPE_SHEET_ID is correct
- Check that the service account has access to your sheet

### "Google credentials file not found"
- Download credentials.json from Google Cloud Console
- Place it in your project root directory
- Make sure GOOGLE_CREDENTIALS_PATH points to the right file

### "AI API validation failed"
- Check your OpenAI or Anthropic API key is correct
- Ensure you have sufficient API credits
- Try the other AI provider if one isn't working

### Shopping list creation fails
- Verify SHOPPING_DOC_ID is correct
- Check that service account has Editor access to the shared document
- Make sure Google Docs API is enabled

## Contributing

This meal planner is designed to be easily customizable:

- Modify `src/config.py` to add new configuration options
- Extend `src/meal_planner.py` to add new AI planning strategies
- Update `src/recipe_parser.py` to support new recipe sites
- Enhance `src/shopping_list.py` for better ingredient consolidation

## License

MIT License - feel free to modify and distribute!
