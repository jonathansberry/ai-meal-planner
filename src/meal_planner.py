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
import logging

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

    def generate_meal_plan(self, user_prompt: Optional[str] = None, force: bool = False, week_offset: int = 0) -> Dict[str, Any]:
        """Generate a weekly meal plan with sophisticated prompt understanding"""

        # Load data from Google Sheets
        recipes_df = self.google_client.get_recipe_data()
        history_df = self.google_client.get_meal_history()
        preferences = self.google_client.get_family_preferences()

        if recipes_df.empty:
            raise ValueError("No recipes found in database. Please add recipes to your Google Sheet first.")

        # Check if meal plan dates already exist in history
        week_start = self._get_next_friday(week_offset)
        if force:
            self._clear_conflicting_meal_history(history_df, week_start)
            # Reload history after clearing
            history_df = self.google_client.get_meal_history()
        else:
            self._check_for_existing_meal_history(history_df, week_start)

        # Parse user prompt for special instructions
        prompt_analysis = self._analyze_user_prompt(user_prompt, recipes_df, history_df)

        # Filter recipes based on analysis (may override cooldown if requested)
        available_recipes = self._filter_recipes_with_overrides(
            recipes_df, history_df, prompt_analysis
        )

        # Generate meal plan using AI with enhanced context
        meal_plan, conversation_history = self._ai_generate_meal_plan(
            available_recipes, preferences, user_prompt, prompt_analysis
        )

        # Add metadata and prepare for storage
        week_start = self._get_next_friday(week_offset)
        meal_plan_with_meta = {
            'week_start': week_start.strftime('%Y-%m-%d'),
            'generated_at': datetime.now().isoformat(),
            'user_prompt': user_prompt or "Standard weekly meal plan",
            'prompt_analysis': prompt_analysis,
            'week_offset': week_offset,
            'meals': meal_plan,
            'conversation_history': conversation_history
        }

        return meal_plan_with_meta

    def generate_meal_plan_with_feedback(self, feedback: str, previous_meal_plan: Dict,
                                         force: bool = False, week_offset: int = 0) -> Dict[str, Any]:
        """Generate a revised meal plan based on user feedback using conversation history"""

        # Load data from Google Sheets
        recipes_df = self.google_client.get_recipe_data()
        history_df = self.google_client.get_meal_history()
        preferences = self.google_client.get_family_preferences()

        if recipes_df.empty:
            raise ValueError("No recipes found in database. Please add recipes to your Google Sheet first.")

        # Check if meal plan dates already exist in history
        week_start = self._get_next_friday(week_offset)
        if force:
            self._clear_conflicting_meal_history(history_df, week_start)
            # Reload history after clearing
            history_df = self.google_client.get_meal_history()
        else:
            self._check_for_existing_meal_history(history_df, week_start)

        # Parse user feedback for special instructions
        prompt_analysis = self._analyze_user_prompt(feedback, recipes_df, history_df)

        # Filter recipes based on analysis
        available_recipes = self._filter_recipes_with_overrides(
            recipes_df, history_df, prompt_analysis
        )

        # Get conversation history from previous meal plan
        conversation_history = previous_meal_plan.get('conversation_history', [])

        # Generate revised meal plan using conversation history
        meal_plan, updated_conversation = self._ai_generate_meal_plan(
            available_recipes, preferences, feedback, prompt_analysis, conversation_history
        )

        # Add metadata and prepare for storage
        meal_plan_with_meta = {
            'week_start': week_start.strftime('%Y-%m-%d'),
            'generated_at': datetime.now().isoformat(),
            'user_prompt': previous_meal_plan.get('user_prompt', '') + f" -> FEEDBACK: {feedback}",
            'prompt_analysis': prompt_analysis,
            'week_offset': week_offset,
            'meals': meal_plan,
            'conversation_history': updated_conversation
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
    "cooldown_overrides": ["recipe_id1", "recipe_id2"],
    "required_recipes": [
        {{"recipe_id": "123", "day": "sunday", "meal": "dinner", "servings": 8, "reason": "special occasion"}},
        {{"recipe_id": "takeaway_meal_out_id", "day": "friday", "meal": "dinner", "servings": 4, "reason": "user requested takeaway"}}
    ],
    "excluded_recipes": ["recipe_id3"],
    "special_constraints": ["vegetarian week", "easy weeknight meals", "kid-friendly"],
    "serving_adjustments": {{"sunday_lunch": 8, "friday_dinner": 2}},
    "ingredient_preferences": ["use up ground beef", "summer vegetables", "minimal fresh ingredients"],
    "difficulty_preferences": {{"friday": "easy", "monday": "easy", "tuesday": "easy"}},
    "cuisine_preferences": ["at least 2 Italian", "no Asian this week"],
    "schedule_considerations": ["working late Mon-Wed", "traveling weekend"],
    "leftover_ingredients": ["roast chicken", "tomatoes"],
    "dietary_modifications": ["vegetarian except Friday"]
}}

IMPORTANT INSTRUCTIONS:
- When a user requests specific ingredients (like "fish with chorizo"), look for recipes containing those ingredients and put them in required_recipes, NOT excluded_recipes
- If user mentions specific meals for specific days ("Friday evening", "Sunday lunch"), create required_recipes entries for those days
- Only exclude recipes that the user explicitly says they don't want
- CRITICAL: When user says "takeaway", "meal out", "eating out", or similar terms, they are referring to the "Takeaway / Meal out" recipe in the database - find this recipe ID and add it to required_recipes for the specified day/meal
- Look for recipe names containing "Takeaway" or "Meal out" when user mentions these terms
- Do NOT interpret "takeaway" or "meal out" as meaning "skip this meal" or "don't plan this day"
- Be generous in interpretation - extract any relevant constraints, preferences, or special requests.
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

            # Remove inline comments that might break JSON parsing
            ai_response = re.sub(r'//.*$', '', ai_response, flags=re.MULTILINE)
            ai_response = ai_response.strip()

            try:
                return json.loads(ai_response)
            except json.JSONDecodeError as e:
                print(f"JSON parsing error: {e}")
                print(f"AI response that failed to parse:")
                print("=" * 50)
                print(ai_response)
                print("=" * 50)
                raise e

        except Exception as e:
            logging.exception(f"Error analyzing prompt: {e}")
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

    def _find_takeaway_recipe_id(self, recipes_df: pd.DataFrame) -> Optional[str]:
        """Find the recipe ID for the takeaway/meal out recipe"""
        takeaway_recipe = recipes_df[
            recipes_df['name'].str.contains('takeaway|meal out', case=False, na=False) |
            recipes_df['name'].str.contains('Takeaway / Meal out', case=False, na=False)
        ]
        
        if not takeaway_recipe.empty:
            return str(takeaway_recipe.iloc[0]['recipe_id'])
        return None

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

        return available_recipes

    def _ai_generate_meal_plan(self, available_recipes: pd.DataFrame,
                               preferences: Dict, user_prompt: Optional[str],
                               prompt_analysis: Dict, conversation_history: Optional[list] = None) -> tuple[Dict, list]:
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
            if conversation_history:
                # Use existing conversation history for follow-up requests
                messages = conversation_history.copy()
                # Add new user message
                messages.append({"role": "user", "content": user_message})
            else:
                # Initial request - create new conversation
                if self.ai_provider == "openai":
                    messages = [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_message}
                    ]
                else:  # Anthropic doesn't use system role the same way
                    messages = [
                        {"role": "user", "content": f"{system_prompt}\n\n{user_message}"}
                    ]

            if self.ai_provider == "openai":
                response = self.ai_client.chat.completions.create(
                    model=Config.OPENAI_MEAL_PLANNING_MODEL,
                    messages=messages,
                    temperature=0.2,  # Lower temperature for more consistent planning
                    max_tokens=2500
                )
                ai_response = response.choices[0].message.content.strip()
                # Add AI response to conversation history
                messages.append({"role": "assistant", "content": ai_response})

            elif self.ai_provider == "anthropic":
                response = self.ai_client.messages.create(
                    model=Config.ANTHROPIC_MEAL_PLANNING_MODEL,
                    max_tokens=2500,
                    temperature=0.2,
                    messages=messages
                )
                ai_response = response.content[0].text.strip()
                # Add AI response to conversation history
                messages.append({"role": "assistant", "content": ai_response})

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

            return validated_plan, messages

        except Exception as e:
            print(f"Error generating enhanced meal plan: {e}")
            return self._fallback_meal_plan(available_recipes), []

    def _build_enhanced_system_prompt(self, meal_schedule: Dict,
                                    preferences: Dict, prompt_analysis: Dict) -> str:
        """Build sophisticated system prompt with constraint awareness"""

        base_prompt = f"""You are an expert meal planner with deep understanding of cooking, nutrition, and family dynamics. Generate a weekly meal plan that thoughtfully addresses all user requirements.

MEAL SCHEDULE (only plan meals listed here):
{json.dumps(meal_schedule, indent=2)}

CRITICAL REQUIREMENT: You MUST plan ALL meals in the schedule above. Even if the user only mentions specific days or preferences, you must still plan the complete week. Do not skip any days or meals from the schedule.

REQUIRED STRUCTURE: Your response must include every day and meal from the schedule. For example:
{{
  "monday": {{"dinner": {{"recipe_id": "some_recipe_id", "servings": 3, "notes": "description"}}}},
  "tuesday": {{"dinner": {{"recipe_id": "some_recipe_id", "servings": 3, "notes": "description"}}}},
  "wednesday": {{"dinner": {{"recipe_id": "some_recipe_id", "servings": 3, "notes": "description"}}}},
  "thursday": {{"dinner": {{"recipe_id": "some_recipe_id", "servings": 3, "notes": "description"}}}},
  "friday": {{"dinner": {{"recipe_id": "some_recipe_id", "servings": 3, "notes": "description"}}}},
  "saturday": {{"lunch": {{"recipe_id": "some_recipe_id", "servings": 3, "notes": "description"}}, "dinner": {{"recipe_id": "some_recipe_id", "servings": 3, "notes": "description"}}}},
  "sunday": {{"lunch": {{"recipe_id": "some_recipe_id", "servings": 3, "notes": "description"}}, "dinner": {{"recipe_id": "some_recipe_id", "servings": 3, "notes": "description"}}}},
  "planning_notes": "detailed explanation",
  "ingredient_synergies": ["example synergy"],
  "prep_workflow": ["example workflow"]
}}

FAMILY PREFERENCES:
{json.dumps(preferences, indent=2) if preferences else "None specified"}

STANDING WEEKLY DEFAULTS:
- Friday dinner should be "Takeaway / Meal out" by default, but user has explicitly requested otherwise in this case
- Follow user's specific meal requests exactly as specified

IMPORTANT NOTE ABOUT "TAKEAWAY" AND "MEAL OUT":
- These terms refer to the actual recipe called "Takeaway / Meal out" in your database
- When user says "takeaway on Friday" they mean USE the "Takeaway / Meal out" recipe for Friday
- When user says "meal out on Sunday lunch" they mean USE the "Takeaway / Meal out" recipe for Sunday lunch  
- Do NOT interpret these as "skip this meal" or "don't plan this day"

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
    "friday": {{
        "dinner": {{
            "recipe_id": "takeaway_meal_out_123",
            "servings": 4,
            "notes": "Default Friday takeaway",
            "prep_considerations": "No prep needed"
        }}
    }},
    // ... continue for all scheduled meals
    "planning_notes": "Detailed explanation of how you addressed user requirements",
    "ingredient_synergies": ["Used leftover roast chicken in Saturday dinner and Monday lunch"],
    "prep_workflow": ["Saturday: prep vegetables for week", "Sunday: marinate chicken for Tuesday"]
}}

CRITICAL REMINDERS:
- You MUST include ALL days and meals from the MEAL SCHEDULE above
- If user mentions specific preferences for certain days, apply those preferences but still plan ALL other days too
- Complete weekly meal planning is required - never skip days or meals
"""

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

            # Handle case where meal is a list (e.g., ["lunch", "dinner"])
            meals_to_check = [meal] if isinstance(meal, str) else meal

            for meal_type in meals_to_check:
                if day in meal_plan and meal_type in meal_plan[day]:
                    current_recipe = meal_plan[day][meal_type].get('recipe_id')
                    if current_recipe != recipe_id:
                        print(f"Fixing required recipe: {recipe_id} for {day} {meal_type}")
                        # Update with required recipe
                        recipe_row = available_recipes[
                            available_recipes['recipe_id'].astype(str) == recipe_id
                        ].iloc[0] if not available_recipes[
                            available_recipes['recipe_id'].astype(str) == recipe_id
                        ].empty else None

                        if recipe_row is not None:
                            meal_plan[day][meal_type] = {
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

        for day in ['friday', 'saturday', 'sunday', 'monday', 'tuesday', 'wednesday', 'thursday']:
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

    def _get_next_friday(self, week_offset: int = 0) -> datetime:
        """Get the date of the current or upcoming Friday to start the meal planning week

        Args:
            week_offset: Number of weeks to offset from the current/next Friday (0 = current/next, 1 = following week, etc.)
        """
        today = datetime.now().date()
        days_ahead = 4 - today.weekday()  # Friday is 4
        if days_ahead < 0:  # Friday already passed this week, get next Friday
            days_ahead += 7
        # Add the week offset
        days_ahead += (week_offset * 7)
        return datetime.combine(today + timedelta(days=days_ahead), datetime.min.time())

    def save_meal_plan_to_history(self, meal_plan: Dict) -> bool:
        """Save the generated meal plan to Google Sheets history"""
        try:
            meal_entries = []
            week_start = meal_plan['week_start']
            base_date = datetime.strptime(week_start, '%Y-%m-%d')

            day_mapping = {
                'friday': 0, 'saturday': 1, 'sunday': 2, 'monday': 3,
                'tuesday': 4, 'wednesday': 5, 'thursday': 6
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
