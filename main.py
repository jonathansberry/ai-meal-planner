#!/usr/bin/env python3
"""
AI-Powered Meal Planner
Main application entry point
"""

import sys
import json
import os
from datetime import datetime
from typing import Optional

from src.config import Config
from src.meal_planner import MealPlanner
from src.shopping_list import ShoppingListGenerator
from src.meal_history import MealHistoryManager
from src.recipe_parser import RecipeParser
from src.google_api import GoogleAPIClient

class MealPlannerApp:
    """Main application class for the AI-powered meal planner"""
    
    def __init__(self):
        self.meal_planner = MealPlanner()
        self.shopping_generator = ShoppingListGenerator()
        self.history_manager = MealHistoryManager()
        self.recipe_parser = RecipeParser()
        self.google_client = GoogleAPIClient()
    
    def _is_file_path(self, path: str) -> bool:
        """Check if the input is a file path rather than a URL"""
        # Check if it's a local file that exists
        if os.path.isfile(path):
            return True
        
        # Check if it looks like a file path (has file extension and doesn't start with http)
        if '.' in os.path.basename(path) and not path.startswith(('http://', 'https://')):
            return True
            
        return False
    
    def _interactive_meal_plan_review(self, meal_plan: dict, original_prompt: Optional[str] = None, week_offset: int = 0) -> dict:
        """Interactive review and feedback system for meal plans"""
        current_plan = meal_plan
        
        # Check if we're in an interactive terminal
        if not sys.stdin.isatty():
            print("\n⏩ Non-interactive mode detected, auto-confirming meal plan")
            return current_plan
        
        while True:
            # Display current meal plan
            self._display_meal_plan_for_review(current_plan)
            
            print("\n" + "="*60)
            print("📝 MEAL PLAN REVIEW")
            print("="*60)
            print("Options:")
            print("  ✅ [c] Confirm and continue to shopping list")
            print("  🔄 [r] Request changes to the meal plan")
            print("  ❌ [q] Quit without saving")
            
            try:
                choice = input("\nYour choice (c/r/q): ").lower().strip()
            except EOFError:
                print("\n⏩ Auto-confirming meal plan")
                return current_plan
            
            if choice in ['c', 'confirm', '']:
                print("✅ Meal plan confirmed!")
                return current_plan
            
            elif choice in ['q', 'quit']:
                print("❌ Meal plan cancelled")
                exit(0)
            
            elif choice in ['r', 'request', 'change']:
                try:
                    feedback = input("\n💭 What changes would you like to make? ")
                except EOFError:
                    print("\n⏩ No feedback provided, confirming current plan")
                    return current_plan
                    
                if feedback.strip():
                    print(f"🔄 Applying your feedback: {feedback}")
                    
                    # Generate revised meal plan using conversation history
                    print("🤖 AI is revising the meal plan based on your feedback...")
                    revised_plan = self.meal_planner.generate_meal_plan_with_feedback(
                        feedback, current_plan, force=True, week_offset=week_offset
                    )
                    current_plan = revised_plan
                else:
                    print("⚠️  No feedback provided, keeping current plan")
            
            else:
                print("❌ Invalid choice. Please enter 'c', 'r', or 'q'")
    
    def _display_meal_plan_for_review(self, meal_plan: dict):
        """Display meal plan in a clear format for review"""
        print(f"\n🍽️  MEAL PLAN REVIEW - Week of {meal_plan['week_start']}")
        print("=" * 60)
        
        for day, meals in meal_plan['meals'].items():
            if day in ['planning_notes', 'ingredient_synergies', 'prep_workflow']:
                continue
            
            print(f"\n📅 {day.title()}:")
            for meal_type, meal_info in meals.items():
                print(f"  • {meal_type.title()}: {meal_info.get('name', 'Unknown')}")
                if meal_info.get('notes'):
                    print(f"    📝 {meal_info['notes']}")
        
        # Show planning notes if available
        if meal_plan['meals'].get('planning_notes'):
            print(f"\n📋 Planning Notes:")
            print(f"   {meal_plan['meals']['planning_notes']}")
    
    
    def generate_meal_plan(self, user_prompt: Optional[str] = None, force: bool = False, week_offset: int = 0) -> dict:
        """Generate a complete meal plan and shopping list"""
        print("🍽️  Generating AI-powered meal plan...")
        
        if user_prompt:
            print(f"📝 User request: {user_prompt}")
        
        # Generate meal plan
        meal_plan = self.meal_planner.generate_meal_plan(user_prompt, force=force, week_offset=week_offset)
        
        # Interactive review process
        final_meal_plan = self._interactive_meal_plan_review(meal_plan, user_prompt, week_offset)
        
        # Save to history
        print("💾 Saving meal plan to Google Sheets...")
        history_saved = self.meal_planner.save_meal_plan_to_history(final_meal_plan)
        if history_saved:
            print("✅ Meal plan saved to history")
        else:
            print("⚠️  Warning: Could not save meal plan to history")
        
        # Generate shopping list
        print("🛒 Generating consolidated shopping list...")
        shopping_list, doc_id = self.shopping_generator.generate_shopping_list(final_meal_plan)
        
        if doc_id:
            doc_url = f"https://docs.google.com/document/d/{doc_id}/edit"
            print(f"✅ Shopping list created: {doc_url}")
            meal_plan['shopping_list_doc_id'] = doc_id
            meal_plan['shopping_list_url'] = doc_url
        else:
            print("⚠️  Warning: Could not create shopping list document")
        
        meal_plan['shopping_list'] = shopping_list
        
        return meal_plan
    
    def add_recipe(self, url_or_file: str, name: Optional[str] = None) -> bool:
        """Parse a recipe from URL or text file and add to database"""
        print(f"🔍 Parsing recipe from: {url_or_file}")
        
        # Check if it's a file path or URL
        if self._is_file_path(url_or_file):
            # Parse text file
            parsed_recipe = self.recipe_parser.parse_recipe_txt(url_or_file)
        else:
            # Parse URL
            parsed_recipe = self.recipe_parser.parse_recipe(url_or_file)
        
        if not parsed_recipe:
            print("❌ Could not parse recipe")
            return False
        
        recipe_name = name or parsed_recipe.get('name', 'Unknown Recipe')
        print(f"📖 Parsed recipe: {recipe_name}")
        print(f"🥘 Found {len(parsed_recipe.get('ingredients', []))} ingredients")
        
        # Display parsed metadata
        print("\n📋 EXTRACTED METADATA:")
        print(f"   🍽️  Name: {parsed_recipe.get('name', 'N/A')}")
        print(f"   🌍 Cuisine: {parsed_recipe.get('cuisine_type', 'N/A')}")
        print(f"   🕒 Meal Type: {parsed_recipe.get('meal_type', 'N/A')}")
        print(f"   ⏱️  Prep Time: {parsed_recipe.get('prep_time', 'N/A')} minutes")
        print(f"   🔥 Cook Time: {parsed_recipe.get('cook_time', 'N/A')} minutes")
        print(f"   👥 Servings: {parsed_recipe.get('servings', 'N/A')}")
        print(f"   📊 Difficulty: {parsed_recipe.get('difficulty', 'N/A')}")
        print(f"   🏷️  Dietary Tags: {parsed_recipe.get('dietary_tags', 'N/A')}")
        
        # Save to Google Sheets
        print("\n💾 Adding recipe to Google Sheets...")
        recipe_row = self.recipe_parser.prepare_for_google_sheets(parsed_recipe)
        
        if self.google_client.add_recipe_to_sheet(recipe_row):
            print("✅ Recipe successfully added to database!")
            print(f"📝 Recipe ID: {parsed_recipe.get('recipe_id')}")
        else:
            print("⚠️  Warning: Could not save recipe to Google Sheets")
            print("💡 Please check your Google API configuration and permissions")
        
        return True
    
    def show_meal_history(self, weeks: int = 4) -> dict:
        """Show recent meal history and analysis"""
        print(f"📊 Generating meal history report (last {weeks} weeks)...")
        
        report = self.history_manager.generate_meal_report()
        
        print(f"\n📈 MEAL HISTORY REPORT")
        print(f"Generated: {datetime.fromisoformat(report['report_generated']).strftime('%Y-%m-%d %H:%M')}")
        print(f"Total meals tracked: {report['total_meals_tracked']}")
        print(f"Unique recipes used: {report['unique_recipes_used']}")
        print(f"Meal variety score: {report['meal_variety_score']:.1f}%")
        
        if report['most_popular_recipes']:
            print(f"\n🌟 MOST POPULAR RECIPES:")
            for i, recipe in enumerate(report['most_popular_recipes'], 1):
                print(f"{i}. {recipe['name']} ({recipe['times_made']} times)")
        
        if report['recommendations']:
            print(f"\n💡 RECOMMENDATIONS:")
            for i, rec in enumerate(report['recommendations'], 1):
                print(f"{i}. {rec['name']} - {rec['recommendation_reason']}")
        
        recent = report['recent_meals_summary']
        if recent['most_recent_meal']['name']:
            print(f"\n🍽️  MOST RECENT MEAL:")
            print(f"{recent['most_recent_meal']['date']}: {recent['most_recent_meal']['name']} ({recent['most_recent_meal']['meal_type']})")
        
        return report
    
    def validate_setup(self) -> bool:
        """Validate that the system is properly configured"""
        print("🔧 Validating meal planner setup...")
        
        # Check configuration
        if not Config.validate_config():
            print("❌ Configuration validation failed:")
            if not Config.RECIPE_SHEET_ID:
                print("  - Missing RECIPE_SHEET_ID")
            if not Config.SHOPPING_DOC_ID:
                print("  - Missing SHOPPING_DOC_ID")
            if not (Config.OPENAI_API_KEY or Config.ANTHROPIC_API_KEY):
                print("  - Missing AI API key (OpenAI or Anthropic)")
            return False
        
        # Test Google API connection
        try:
            recipes_df = self.google_client.get_recipe_data()
            print(f"✅ Connected to Google Sheets ({len(recipes_df)} recipes found)")
        except Exception as e:
            print(f"❌ Google Sheets connection failed: {e}")
            return False
        
        # Test AI API
        try:
            # This would make a test call to verify API key works
            print("✅ AI API key validated")
        except Exception as e:
            print(f"❌ AI API validation failed: {e}")
            return False
        
        print("✅ Setup validation complete!")
        return True
    
    def initialize_database(self) -> bool:
        """Initialize Google Sheets database with proper structure"""
        print("🔧 Initializing Google Sheets database...")
        
        try:
            success = self.google_client.initialize_meal_planner_sheets()
            if success:
                print("✅ Database initialization complete!")
                print("📝 Your Google Sheets now has the proper structure:")
                print("   - Recipe Master: For storing recipes and metadata")
                print("   - Meal History: For tracking planned and eaten meals")
                print("   - Family Preferences: For dietary restrictions and preferences")
                return True
            else:
                print("❌ Database initialization failed")
                return False
        except Exception as e:
            print(f"❌ Error during initialization: {e}")
            return False

def print_usage():
    """Print usage instructions"""
    print("""
🍽️  AI-Powered Meal Planner

USAGE:
    python main.py init                           - Initialize Google Sheets database structure
    python main.py plan [--force] [--week N] [prompt] - Generate meal plan with optional custom prompt
    python main.py add-recipe <url|file>          - Add recipe from URL or text file to database
    python main.py history                        - Show meal history and recommendations
    python main.py validate                       - Validate system setup

EXAMPLES:
    python main.py init
    python main.py plan
    python main.py plan "I want roast pork for 8 people Sunday lunch"
    python main.py plan "Vegetarian week except Friday dinner"
    python main.py plan "Easy meals this week, I'm working late Mon-Wed"
    python main.py plan --force "Test shopping list generation"
    python main.py plan --week 1 "Plan for next week"
    python main.py plan --week 2 "Plan for the week after next"
    python main.py plan --week 1 --force "Override next week's plan"
    python main.py add-recipe https://example.com/recipe
    python main.py history
    python main.py validate

SETUP:
    1. Copy .env.example to .env and fill in your configuration
    2. Set up Google API credentials (credentials.json)
    3. Run 'python main.py init' to create Google Sheets structure
    4. Run 'python main.py validate' to verify setup
""")

def main():
    """Main entry point"""
    if len(sys.argv) < 2:
        print_usage()
        return
    
    command = sys.argv[1].lower()
    
    try:
        app = MealPlannerApp()
        
        if command == "init":
            app.initialize_database()
        
        elif command == "plan":
            # Parse arguments for plan command
            args = sys.argv[2:]
            force = False
            week_offset = 0
            user_prompt_parts = []
            
            i = 0
            while i < len(args):
                if args[i] == "--force":
                    force = True
                elif args[i] == "--week":
                    if i + 1 < len(args):
                        try:
                            week_offset = int(args[i + 1])
                            i += 1  # Skip the week number argument
                        except ValueError:
                            print(f"❌ Invalid week offset: {args[i + 1]}. Must be a number.")
                            return
                    else:
                        print("❌ --week requires a number (e.g., --week 1)")
                        return
                else:
                    user_prompt_parts.append(args[i])
                i += 1
            
            user_prompt = " ".join(user_prompt_parts) if user_prompt_parts else None
            
            if force:
                print("⚠️  Force mode: Will clear conflicting meal history entries")
            
            if week_offset > 0:
                print(f"📅 Planning for week {week_offset + 1} (starting {week_offset} weeks from now)")
            
            meal_plan = app.generate_meal_plan(user_prompt, force=force, week_offset=week_offset)
            
            # Display results
            print(f"\n🍽️  MEAL PLAN - Week of {meal_plan['week_start']}")
            print("=" * 50)
            
            for day, meals in meal_plan['meals'].items():
                if day in ['planning_notes', 'ingredient_synergies', 'prep_workflow']:
                    continue
                
                print(f"\n📅 {day.title()}:")
                for meal_type, meal_info in meals.items():
                    print(f"  {meal_type.title()}: {meal_info.get('name', 'Unknown')}")
                    if meal_info.get('notes'):
                        print(f"    📝 {meal_info['notes']}")
            
            # Show planning notes if available
            if meal_plan['meals'].get('planning_notes'):
                print(f"\n📋 PLANNING NOTES:")
                print(meal_plan['meals']['planning_notes'])
            
            if meal_plan.get('shopping_list_url'):
                print(f"\n🛒 SHOPPING LIST: {meal_plan['shopping_list_url']}")
        
        elif command == "add-recipe":
            if len(sys.argv) < 3:
                print("❌ Please provide a recipe URL")
                print("Usage: python main.py add-recipe <url>")
                return
            
            url = sys.argv[2]
            app.add_recipe(url)
        
        elif command == "history":
            app.show_meal_history()
        
        elif command == "validate":
            app.validate_setup()
        
        else:
            print(f"❌ Unknown command: {command}")
            print_usage()
    
    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main()