import json
import re
from datetime import datetime, timedelta
from typing import Dict, Optional, Any
import pandas as pd
import openai
import anthropic
from .config import Config
from .google_api import GoogleAPIClient
from .recipe_parser import RecipeParser


class MealPlanner:
    """AI-powered meal planner with sophisticated prompt understanding"""

    def __init__(self):
        self.google_client = GoogleAPIClient()
        self.recipe_parser = RecipeParser()

        # Initialize AI client
        if Config.OPENAI_API_KEY:
            openai.api_key = Config.OPENAI_API_KEY
            self.ai_client = openai
            self.ai_provider = "openai"
        elif Config.ANTHROPIC_API_KEY:
            self.ai_client = anthropic.Anthropic(api_key=Config.ANTHROPIC_API_KEY)
            self.ai_provider = "anthropic"
        else:
            raise ValueError("Either OpenAI or Anthropic API key required for meal planning")

    def generate_meal_plan(self, user_prompt: Optional[str] = None, force: bool = False) -> Dict[str, Any]:
        """Generate a weekly meal plan with sophisticated prompt understanding"""

        # Load data from Google Sheets
        recipes_df = self.google_client.get_recipe_data()
        history_df = self.google_client.get_meal_history()
        preferences = self.google_client.get_family_preferences()

        if recipes_df.empty:
            raise ValueError("No recipes found in database. Please add recipes to your Google Sheet first.")

        # Check if meal plan dates already exist in history
        week_start = self._get_next_monday()
        if force:
            self._clear_conflicting_meal_history(history_df, week_start)
            # Reload history after clearing
            history_df = self.google_client.get_meal_history()
        else:
            self._check_for_existing_meal_history(history_df, week_start)

        # Parse user prompt for special instructions
        prompt_analysis = self._analyze_user_prompt(user_prompt, recipes_df, history_df)
        print(f"Debug: prompt_analysis = {prompt_analysis}")

        # Filter recipes based on analysis (may override cooldown if requested)
        available_recipes = self._filter_recipes_with_overrides(
            recipes_df, history_df, prompt_analysis
        )

        # Generate meal plan using AI with enhanced context
        meal_plan = self._ai_generate_meal_plan(
            available_recipes, preferences, user_prompt, prompt_analysis
        )

        # Add metadata and prepare for storage
        week_start = self._get_next_monday()
        meal_plan_with_meta = {
            'week_start': week_start.strftime('%Y-%m-%d'),
            'generated_at': datetime.now().isoformat(),
            'user_prompt': user_prompt or "Standard weekly meal plan",
            'prompt_analysis': prompt_analysis,
            'meals': meal_plan
        }

        return meal_plan_with_meta

    def _analyze_user_prompt(self, user_prompt: Optional[str],
                           recipes_df: pd.DataFrame, history_df: pd.DataFrame) -> Dict[str, Any]:
        """Analyze user prompt for special instructions and constraints"""
        if not user_prompt:
            return {
                'cooldown_overrides': [],
                'required_recipes': [],
                'excluded_recipes': [],
                'special_constraints': [],
                'serving_adjustments': {},
                'ingredient_preferences': [],
                'difficulty_preferences': {},
                'cuisine_preferences': [],
                'schedule_considerations': [],
                'leftover_ingredients': [],
                'dietary_modifications': []
            }

        # Use AI to analyze the prompt for structured information
        analysis_prompt = f"""
Analyze this meal planning request and extract structured information:

USER REQUEST: "{user_prompt}"

AVAILABLE RECIPES: {self._get_recipe_names_and_ids(recipes_df)}

RECENT MEAL HISTORY: {self._get_recent_history_summary(history_df)}

Extract and return a JSON object with:
{{
    "cooldown_overrides": ["recipe_id1", "recipe_id2"] // recipes user wants to repeat despite cooldown,
    "required_recipes": [
        {{"recipe_id": "123", "day": "sunday", "meal": "dinner", "servings": 8, "reason": "special occasion"}}
    ], // specific recipes user mentioned wanting
    "excluded_recipes": ["recipe_id3"], // recipes to avoid
    "special_constraints": ["vegetarian week", "easy weeknight meals", "kid-friendly"], // dietary or difficulty constraints
    "serving_adjustments": {{"sunday_lunch": 8, "friday_dinner": 2}}, // non-standard serving sizes
    "ingredient_preferences": ["use up ground beef", "summer vegetables", "minimal fresh ingredients"], // ingredient-based requests
    "difficulty_preferences": {{"monday": "easy", "tuesday": "easy", "wednesday": "easy"}}, // day-specific difficulty
    "cuisine_preferences": ["at least 2 Italian", "no Asian this week"], // cuisine requirements
    "schedule_considerations": ["working late Mon-Wed", "traveling weekend"], // timing constraints
    "leftover_ingredients": ["roast chicken", "tomatoes"], // ingredients to use up
    "dietary_modifications": ["vegetarian except Friday"] // temporary dietary changes
}}

Be generous in interpretation - extract any relevant constraints, preferences, or special requests.
"""

        try:
            if self.ai_provider == "openai":
                response = self.ai_client.chat.completions.create(
                    model=Config.OPENAI_MEAL_PLANNING_MODEL,
                    messages=[
                        {"role": "system", "content": "You are an expert at understanding meal planning requests. Extract structured information from user prompts."},
                        {"role": "user", "content": analysis_prompt}
                    ],
                    temperature=0.1,
                    max_tokens=1000
                )
                ai_response = response.choices[0].message.content.strip()

            elif self.ai_provider == "anthropic":
                response = self.ai_client.messages.create(
                    model=Config.ANTHROPIC_MEAL_PLANNING_MODEL,
                    max_tokens=1000,
                    temperature=0.1,
                    messages=[
                        {"role": "user", "content": f"You are an expert at understanding meal planning requests. Extract structured information from user prompts.\n\n{analysis_prompt}"}
                    ]
                )
                ai_response = response.content[0].text.strip()
            # Extract JSON from response using regex to handle any formatting
            json_match = re.search(r'\{.*\}', ai_response, re.DOTALL)
            if json_match:
                ai_response = json_match.group(0)
            else:
                ai_response = ai_response.strip()

            return json.loads(ai_response)

        except Exception as e:
            print(f"Error analyzing prompt: {e}")
            return {
                'specific_recipes': [],
                'serving_overrides': {},
                'dietary_constraints': [],
                'cooldown_overrides': [],
                'ingredient_preferences': [],
                'schedule_constraints': {},
                'cuisine_preferences': []
            }

    def _check_for_existing_meal_history(self, history_df: pd.DataFrame, week_start: datetime) -> None:
        """Check if meal history already exists for the week we're about to plan"""
        if history_df.empty:
            return

        # Calculate the date range for this week
        week_dates = {(week_start + timedelta(days=i)).strftime('%Y-%m-%d') for i in range(7)}

        # Check if any of these dates exist in history
        if 'date' in history_df.columns:
            existing_dates = set(history_df['date'].astype(str).values)
            conflicting_dates = week_dates.intersection(existing_dates)

            if conflicting_dates:
                sorted_dates = sorted(conflicting_dates)
                raise ValueError(
                    f"Meal history already exists for dates: {', '.join(sorted_dates)}\n"
                    f"Please clear these entries from your 'Meal History' sheet in Google Sheets "
                    f"before generating a new meal plan for week starting {week_start.strftime('%Y-%m-%d')}."
                )

    def _clear_conflicting_meal_history(self, history_df: pd.DataFrame, week_start: datetime) -> None:
        """Clear meal history entries that conflict with the week we're about to plan"""
        if history_df.empty:
            return

        # Calculate the date range for this week
        week_dates = {(week_start + timedelta(days=i)).strftime('%Y-%m-%d') for i in range(7)}

        # Check if any of these dates exist in history
        if 'date' in history_df.columns:
            existing_dates = set(history_df['date'].astype(str).values)
            conflicting_dates = week_dates.intersection(existing_dates)

            if conflicting_dates:
                sorted_dates = sorted(conflicting_dates)
                print(f"🗑️  Clearing conflicting meal history for dates: {', '.join(sorted_dates)}")
                
                success = self.google_client.clear_meal_history_for_dates(conflicting_dates)
                if success:
                    print(f"✅ Cleared {len(conflicting_dates)} conflicting meal history entries")
                else:
                    print("⚠️  Warning: Failed to clear some meal history entries")
                    raise ValueError("Could not clear conflicting meal history entries")


    def _get_recipe_names_and_ids(self, recipes_df: pd.DataFrame) -> str:
        """Get a summary of available recipes for prompt analysis"""
        recipe_list = []
        for _, recipe in recipes_df.iterrows():
            recipe_list.append(f"ID: {recipe.get('recipe_id', '')}, Name: {recipe.get('name', '')}")
        return "\n".join(recipe_list[:50])  # Limit to prevent token overflow

    def _get_recent_history_summary(self, history_df: pd.DataFrame) -> str:
        """Get recent meal history for context"""
        if history_df.empty:
            return "No recent history"

        # Get last 2 weeks
        cutoff_date = datetime.now() - timedelta(weeks=2)
        recent = history_df[history_df['date'] > cutoff_date]

        if recent.empty:
            return "No recent history"

        history_list = []
        for _, meal in recent.iterrows():
            history_list.append(f"{meal.get('date', '')}: {meal.get('recipe_name', '')} ({meal.get('meal_type', '')})")

        return "\n".join(history_list[-20:])  # Last 20 meals

    def _filter_recipes_with_overrides(self, recipes_df: pd.DataFrame,
                                     history_df: pd.DataFrame,
                                     prompt_analysis: Dict) -> pd.DataFrame:
        """Filter recipes considering user overrides and constraints"""

        # Start with normal cooldown filtering
        if history_df.empty:
            available_recipes = recipes_df.copy()
        else:
            cutoff_date = datetime.now() - timedelta(weeks=Config.COOLDOWN_WEEKS)
            recent_history = history_df[history_df['date'] > cutoff_date]
            recent_recipe_ids = set(recent_history['recipe_id'].dropna().astype(str))
            available_recipes = recipes_df[
                ~recipes_df['recipe_id'].astype(str).isin(recent_recipe_ids)
            ].copy()

        # Add back recipes that user wants to override cooldown for
        cooldown_overrides = prompt_analysis.get('cooldown_overrides', [])
        if cooldown_overrides:
            override_recipes = recipes_df[
                recipes_df['recipe_id'].astype(str).isin(cooldown_overrides)
            ]
            available_recipes = pd.concat([available_recipes, override_recipes]).drop_duplicates()
            print(f"Added {len(override_recipes)} recipes back due to user override")

        # Remove explicitly excluded recipes
        excluded_recipes = prompt_analysis.get('excluded_recipes', [])
        if excluded_recipes:
            available_recipes = available_recipes[
                ~available_recipes['recipe_id'].astype(str).isin(excluded_recipes)
            ]
            print(f"Excluded {len(excluded_recipes)} recipes per user request")

        # Apply dietary constraints
        dietary_modifications = prompt_analysis.get('dietary_modifications', [])
        special_constraints = prompt_analysis.get('special_constraints', [])

        for constraint in dietary_modifications + special_constraints:
            if 'vegetarian' in constraint.lower():
                # Filter for vegetarian recipes (assuming dietary_tags field)
                veg_recipes = available_recipes[
                    available_recipes['dietary_tags'].str.contains('vegetarian', case=False, na=False)
                ]
                if not veg_recipes.empty:
                    available_recipes = veg_recipes
                    print(f"Filtered to {len(veg_recipes)} vegetarian recipes")

            elif 'kid-friendly' in constraint.lower():
                # Prioritize simpler, familiar recipes
                kid_friendly = available_recipes[
                    (available_recipes['difficulty'].str.contains('easy', case=False, na=False)) |
                    (available_recipes['cuisine_type'].str.contains('american|italian', case=False, na=False))
                ]
                if not kid_friendly.empty:
                    available_recipes = kid_friendly
                    print(f"Filtered to {len(kid_friendly)} kid-friendly recipes")

        print(f"Final available recipes after filtering: {len(available_recipes)}")
        return available_recipes

    def _ai_generate_meal_plan(self, available_recipes: pd.DataFrame,
                               preferences: Dict, user_prompt: Optional[str],
                               prompt_analysis: Dict) -> Dict:
        """Generate meal plan with sophisticated AI understanding"""

        # Prepare enhanced context for AI
        recipes_summary = self._prepare_enhanced_recipes_for_ai(available_recipes)
        meal_schedule = Config.MEAL_SCHEDULE

        # Create sophisticated system prompt
        system_prompt = self._build_enhanced_system_prompt(
            meal_schedule, preferences, prompt_analysis
        )

        user_message = self._build_enhanced_user_prompt(
            recipes_summary, user_prompt, prompt_analysis
        )

        try:
            if self.ai_provider == "openai":
                response = self.ai_client.chat.completions.create(
                    model=Config.OPENAI_MEAL_PLANNING_MODEL,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_message}
                    ],
                    temperature=0.2,  # Lower temperature for more consistent planning
                    max_tokens=2500
                )
                ai_response = response.choices[0].message.content.strip()

            elif self.ai_provider == "anthropic":
                response = self.ai_client.messages.create(
                    model=Config.ANTHROPIC_MEAL_PLANNING_MODEL,
                    max_tokens=2500,
                    temperature=0.2,
                    messages=[
                        {"role": "user", "content": f"{system_prompt}\n\n{user_message}"}
                    ]
                )
                ai_response = response.content[0].text.strip()

            # Extract JSON from response using regex to handle any formatting
            json_match = re.search(r'\{.*\}', ai_response, re.DOTALL)
            if json_match:
                ai_response = json_match.group(0)
            else:
                ai_response = ai_response.strip()

            meal_plan = json.loads(ai_response)

            # Enhance with full recipe details and validate
            enhanced_plan = self._enhance_meal_plan(meal_plan, available_recipes)
            validated_plan = self._validate_and_fix_meal_plan(enhanced_plan, available_recipes, prompt_analysis)

            return validated_plan

        except Exception as e:
            print(f"Error generating enhanced meal plan: {e}")
            return self._fallback_meal_plan(available_recipes)

    def _build_enhanced_system_prompt(self, meal_schedule: Dict,
                                    preferences: Dict, prompt_analysis: Dict) -> str:
        """Build sophisticated system prompt with constraint awareness"""

        base_prompt = f"""You are an expert meal planner with deep understanding of cooking, nutrition, and family dynamics. Generate a weekly meal plan that thoughtfully addresses all user requirements.

MEAL SCHEDULE (only plan meals listed here):
{json.dumps(meal_schedule, indent=2)}

FAMILY PREFERENCES:
{json.dumps(preferences, indent=2) if preferences else "None specified"}

FAMILY SIZE: {Config.FAMILY_SIZE}
COOLDOWN PERIOD: {Config.COOLDOWN_WEEKS} weeks (recipes won't repeat within this period)

USER'S SPECIAL REQUIREMENTS:
{json.dumps(prompt_analysis, indent=2)}

ADVANCED PLANNING GUIDELINES:
- REQUIRED RECIPES: Must include recipes specified in required_recipes list, exactly as requested
- COOLDOWN OVERRIDES: Feel free to suggest recipes in cooldown_overrides despite recent use
- SERVING ADJUSTMENTS: Adjust servings per serving_adjustments (some meals feed different numbers)
- DIFFICULTY MATCHING: Match difficulty preferences to specific days (easy for busy days)
- INGREDIENT SYNERGY: When leftover_ingredients specified, prioritize recipes that use them
- CUISINE BALANCE: Meet any cuisine_preferences while maintaining variety
- DIETARY FLEXIBILITY: Handle dietary_modifications (e.g., "vegetarian except Friday")
- PRACTICAL CONSIDERATIONS: Account for schedule_considerations (prep time, advance prep)

MEAL PLANNING STRATEGY:
1. Place required recipes first in their specified slots
2. Consider serving size variations for different days/occasions
3. Balance easy vs complex meals based on weekly schedule
4. Create ingredient synergies (use ingredients across multiple recipes)
5. Plan for leftovers when appropriate (larger batch -> next day lunch)
6. Match cuisines to family preferences and variety goals
7. Consider prep workflows (marinades, advance prep, one-pot meals for busy days)

Return JSON with this structure:
{{
    "monday": {{
        "dinner": {{
            "recipe_id": "123",
            "servings": 4,
            "notes": "Easy weeknight meal",
            "prep_considerations": "Can prep vegetables night before"
        }}
    }},
    // ... continue for all scheduled meals
    "planning_notes": "Detailed explanation of how you addressed user requirements",
    "ingredient_synergies": ["Used leftover roast chicken in Monday dinner and Tuesday lunch"],
    "prep_workflow": ["Sunday: prep vegetables for week", "Monday: marinate chicken for Wednesday"]
}}

CRITICAL: Only include days/meals that appear in the MEAL SCHEDULE above."""

        return base_prompt

    def _build_enhanced_user_prompt(self, recipes_summary: str,
                                  user_prompt: Optional[str],
                                  prompt_analysis: Dict) -> str:
        """Build user message with rich context"""

        message = f"""AVAILABLE RECIPES:
{recipes_summary}

ORIGINAL USER REQUEST:
{user_prompt or "Standard weekly meal plan"}

PARSED REQUIREMENTS SUMMARY:
- Required specific recipes: {len(prompt_analysis.get('required_recipes', []))}
- Cooldown overrides allowed: {len(prompt_analysis.get('cooldown_overrides', []))}
- Special constraints: {', '.join(prompt_analysis.get('special_constraints', [])) or 'None'}
- Ingredient preferences: {', '.join(prompt_analysis.get('ingredient_preferences', [])) or 'None'}
- Schedule considerations: {', '.join(prompt_analysis.get('schedule_considerations', [])) or 'None'}

Please create a meal plan that thoughtfully addresses ALL of these requirements while maintaining nutritional balance and family satisfaction."""

        return message

    def _prepare_enhanced_recipes_for_ai(self, recipes_df: pd.DataFrame) -> str:
        """Prepare recipe data with enhanced context for AI"""
        recipes_list = []

        for _, recipe in recipes_df.iterrows():
            # Add more context about each recipe
            recipe_info = {
                'id': str(recipe.get('recipe_id', '')),
                'name': str(recipe.get('name', '')),
                'cuisine': str(recipe.get('cuisine_type', '')),
                'meal_type': str(recipe.get('meal_type', '')),
                'prep_time': str(recipe.get('prep_time', '')),
                'cook_time': str(recipe.get('cook_time', '')),
                'total_time': str(recipe.get('total_time', '')),
                'servings': str(recipe.get('servings', '')),
                'difficulty': str(recipe.get('difficulty', '')),
                'rating': str(recipe.get('family_rating', '')),
                'dietary_tags': str(recipe.get('dietary_tags', '')),
                'last_made': str(recipe.get('last_made', '')),
                'times_made': str(recipe.get('times_made', '')),
                'url': str(recipe.get('url', ''))
            }

            # Add ingredient preview if available
            ingredients_cached = recipe.get('ingredients_cached')
            if ingredients_cached:
                recipe_info['ingredients_preview'] = str(ingredients_cached)[:200] + "..."

            recipes_list.append(recipe_info)

        return json.dumps(recipes_list, indent=2)

    def _validate_and_fix_meal_plan(self, meal_plan: Dict,
                                   available_recipes: pd.DataFrame,
                                   prompt_analysis: Dict) -> Dict:
        """Validate meal plan meets requirements and fix issues"""

        # Check required recipes are included
        required_recipes = prompt_analysis.get('required_recipes', [])
        for required in required_recipes:
            recipe_id = required.get('recipe_id')
            day = required.get('day')
            meal = required.get('meal')

            if day in meal_plan and meal in meal_plan[day]:
                current_recipe = meal_plan[day][meal].get('recipe_id')
                if current_recipe != recipe_id:
                    print(f"Fixing required recipe: {recipe_id} for {day} {meal}")
                    # Update with required recipe
                    recipe_row = available_recipes[
                        available_recipes['recipe_id'].astype(str) == recipe_id
                    ].iloc[0] if not available_recipes[
                        available_recipes['recipe_id'].astype(str) == recipe_id
                    ].empty else None

                    if recipe_row is not None:
                        meal_plan[day][meal] = {
                            'recipe_id': recipe_id,
                            'name': recipe_row['name'],
                            'servings': required.get('servings', Config.FAMILY_SIZE),
                            'notes': required.get('reason', ''),
                            'url': recipe_row.get('url', '')
                        }

        return meal_plan

    def _enhance_meal_plan(self, meal_plan: Dict, recipes_df: pd.DataFrame) -> Dict:
        """Enhance AI-generated meal plan with full recipe details"""
        enhanced_plan = {}

        # Create recipe lookup
        recipe_lookup = {
            str(row['recipe_id']): row for _, row in recipes_df.iterrows()
        }

        for day, meals in meal_plan.items():
            if day in ['planning_notes', 'ingredient_synergies', 'prep_workflow']:
                enhanced_plan[day] = meals
                continue

            enhanced_plan[day] = {}

            for meal_type, meal_info in meals.items():
                if isinstance(meal_info, dict) and 'recipe_id' in meal_info:
                    recipe_id = str(meal_info['recipe_id'])
                    recipe_row = recipe_lookup.get(recipe_id)

                    if recipe_row is not None:
                        enhanced_plan[day][meal_type] = {
                            'recipe_id': recipe_id,
                            'name': recipe_row.get('name', 'Unknown Recipe'),
                            'url': recipe_row.get('url', ''),
                            'servings': meal_info.get('servings', Config.FAMILY_SIZE),
                            'prep_time': recipe_row.get('prep_time', ''),
                            'cook_time': recipe_row.get('cook_time', ''),
                            'total_time': recipe_row.get('total_time', ''),
                            'difficulty': recipe_row.get('difficulty', ''),
                            'cuisine_type': recipe_row.get('cuisine_type', ''),
                            'dietary_tags': recipe_row.get('dietary_tags', ''),
                            'family_rating': recipe_row.get('family_rating', ''),
                            'notes': meal_info.get('notes', ''),
                            'prep_considerations': meal_info.get('prep_considerations', ''),
                            'ingredients_cached': recipe_row.get('ingredients_cached', '')
                        }

        return enhanced_plan

    def _fallback_meal_plan(self, recipes_df: pd.DataFrame) -> Dict:
        """Enhanced fallback meal plan"""
        print("Using enhanced fallback meal planning...")

        meal_plan = {}
        available_recipes = recipes_df.sample(n=min(len(recipes_df), 15)).to_dict('records')
        recipe_index = 0

        for day in ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday']:
            meals = Config.get_meals_for_day(day)
            meal_plan[day] = {}

            for meal_type in meals:
                if recipe_index < len(available_recipes):
                    recipe = available_recipes[recipe_index]
                    meal_plan[day][meal_type] = {
                        'recipe_id': str(recipe.get('recipe_id', '')),
                        'name': recipe.get('name', 'Unknown Recipe'),
                        'servings': Config.FAMILY_SIZE,
                        'notes': 'Fallback selection - AI service temporarily unavailable'
                    }
                    recipe_index += 1

        meal_plan['planning_notes'] = "Fallback meal plan generated due to AI service unavailability. Please try again later for intelligent planning."
        return meal_plan

    def _get_next_monday(self) -> datetime:
        """Get the date of the upcoming Monday"""
        today = datetime.now().date()
        days_ahead = 0 - today.weekday()  # Monday is 0
        if days_ahead <= 0:  # Target day already happened this week
            days_ahead += 7
        return datetime.combine(today + timedelta(days=days_ahead), datetime.min.time())

    def save_meal_plan_to_history(self, meal_plan: Dict) -> bool:
        """Save the generated meal plan to Google Sheets history"""
        try:
            meal_entries = []
            week_start = meal_plan['week_start']
            base_date = datetime.strptime(week_start, '%Y-%m-%d')

            day_mapping = {
                'monday': 0, 'tuesday': 1, 'wednesday': 2, 'thursday': 3,
                'friday': 4, 'saturday': 5, 'sunday': 6
            }

            for day, meals in meal_plan['meals'].items():
                if day in ['planning_notes', 'ingredient_synergies', 'prep_workflow']:
                    continue

                meal_date = base_date + timedelta(days=day_mapping.get(day, 0))

                for meal_type, meal_info in meals.items():
                    notes = []
                    if meal_info.get('notes'):
                        notes.append(meal_info['notes'])
                    if meal_info.get('prep_considerations'):
                        notes.append(f"Prep: {meal_info['prep_considerations']}")

                    meal_entries.append({
                        'date': meal_date.strftime('%Y-%m-%d'),
                        'meal_type': meal_type,
                        'recipe_id': meal_info.get('recipe_id', ''),
                        'recipe_name': meal_info.get('name', ''),
                        'family_feedback': '',
                        'notes': ' | '.join(notes)
                    })

            return self.google_client.add_meal_to_history(meal_entries)

        except Exception as e:
            print(f"Error saving meal plan to history: {e}")
            return False
