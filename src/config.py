import os
from typing import Dict, List
from dotenv import load_dotenv

load_dotenv()

class Config:
    """Configuration manager for meal planner settings"""
    
    # Google API Configuration
    GOOGLE_CREDENTIALS_PATH = os.getenv('GOOGLE_CREDENTIALS_PATH', 'credentials.json')
    RECIPE_SHEET_ID = os.getenv('RECIPE_SHEET_ID')
    SHOPPING_DOC_ID = os.getenv('SHOPPING_DOC_ID')  # Pre-created Google Doc for shopping lists
    
    # AI API Configuration
    OPENAI_API_KEY = os.getenv('OPENAI_API_KEY')
    ANTHROPIC_API_KEY = os.getenv('ANTHROPIC_API_KEY')
    
    # AI Model Configuration with sensible defaults
    # Recipe parsing (simpler task, optimize for cost)
    OPENAI_RECIPE_MODEL = os.getenv('OPENAI_RECIPE_MODEL', 'gpt-3.5-turbo')
    ANTHROPIC_RECIPE_MODEL = os.getenv('ANTHROPIC_RECIPE_MODEL', 'claude-3-haiku-20240307')
    
    # Meal planning (complex reasoning, optimize for intelligence)
    OPENAI_MEAL_PLANNING_MODEL = os.getenv('OPENAI_MEAL_PLANNING_MODEL', 'gpt-4o-mini')
    ANTHROPIC_MEAL_PLANNING_MODEL = os.getenv('ANTHROPIC_MEAL_PLANNING_MODEL', 'claude-3-5-haiku-20241022')
    
    # Meal Planning Configuration
    FAMILY_SIZE = int(os.getenv('FAMILY_SIZE', '4'))
    COOLDOWN_WEEKS = int(os.getenv('COOLDOWN_WEEKS', '3'))
    
    # Meal Schedule
    MEAL_SCHEDULE = {
        'monday': os.getenv('MONDAY_MEALS', 'dinner').split(','),
        'tuesday': os.getenv('TUESDAY_MEALS', 'dinner').split(','),
        'wednesday': os.getenv('WEDNESDAY_MEALS', 'dinner').split(','),
        'thursday': os.getenv('THURSDAY_MEALS', 'dinner').split(','),
        'friday': os.getenv('FRIDAY_MEALS', 'dinner').split(','),
        'saturday': os.getenv('SATURDAY_MEALS', 'lunch,dinner').split(','),
        'sunday': os.getenv('SUNDAY_MEALS', 'lunch,dinner').split(','),
    }
    
    @classmethod
    def get_total_meals_per_week(cls) -> int:
        """Calculate total number of meals planned per week"""
        return sum(len(meals) for meals in cls.MEAL_SCHEDULE.values())
    
    @classmethod
    def get_meals_for_day(cls, day: str) -> List[str]:
        """Get list of meals for a specific day"""
        return cls.MEAL_SCHEDULE.get(day.lower(), [])
    
    @classmethod
    def validate_config(cls) -> bool:
        """Validate that required configuration is present"""
        required_fields = [
            cls.RECIPE_SHEET_ID,
            cls.SHOPPING_DOC_ID,
        ]
        
        # At least one AI API key should be present
        ai_api_available = cls.OPENAI_API_KEY or cls.ANTHROPIC_API_KEY
        
        return all(required_fields) and ai_api_available