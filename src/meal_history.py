from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
import pandas as pd
from .google_api import GoogleAPIClient
from .config import Config

class MealHistoryManager:
    """Manage meal history and family feedback"""
    
    def __init__(self):
        self.google_client = GoogleAPIClient()
    
    def get_recent_meals(self, weeks: int = 4) -> pd.DataFrame:
        """Get recent meal history"""
        history_df = self.google_client.get_meal_history()
        
        if history_df.empty:
            return pd.DataFrame()
        
        # Filter to recent weeks
        cutoff_date = datetime.now() - timedelta(weeks=weeks)
        recent_meals = history_df[history_df['date'] > cutoff_date]
        
        return recent_meals.sort_values('date', ascending=False)
    
    def get_recipe_frequency(self) -> Dict[str, Dict]:
        """Get frequency analysis of recipes"""
        history_df = self.google_client.get_meal_history()
        
        if history_df.empty:
            return {}
        
        # Count recipe usage
        recipe_counts = history_df['recipe_id'].value_counts()
        recipe_names = history_df.groupby('recipe_id')['recipe_name'].first()
        last_made = history_df.groupby('recipe_id')['date'].max()
        
        frequency_data = {}
        for recipe_id, count in recipe_counts.items():
            frequency_data[str(recipe_id)] = {
                'name': recipe_names.get(recipe_id, 'Unknown'),
                'times_made': int(count),
                'last_made': last_made.get(recipe_id),
                'frequency_score': self._calculate_frequency_score(count, last_made.get(recipe_id))
            }
        
        return frequency_data
    
    def _calculate_frequency_score(self, times_made: int, last_made: datetime) -> float:
        """Calculate a frequency score for recipe popularity"""
        if not last_made:
            return 0.0
        
        # Base score from usage count
        base_score = times_made * 10
        
        # Recency penalty - older recipes get lower scores
        days_since = (datetime.now() - last_made).days
        recency_penalty = min(days_since / 30, 5.0)  # Max penalty of 5 points
        
        return max(0, base_score - recency_penalty)
    
    def add_family_feedback(self, recipe_id: str, date: str, 
                          feedback: str, rating: Optional[int] = None) -> bool:
        """Add family feedback for a specific meal"""
        try:
            # Find the meal entry to update
            history_df = self.google_client.get_meal_history()
            
            if history_df.empty:
                return False
            
            # This is a simplified approach - in a full implementation,
            # you'd want to update the specific row in Google Sheets
            print(f"Feedback recorded for recipe {recipe_id} on {date}: {feedback}")
            if rating:
                print(f"Rating: {rating}/5")
            
            # TODO: Implement Google Sheets row update
            return True
            
        except Exception as e:
            print(f"Error adding feedback: {e}")
            return False
    
    def get_meal_recommendations(self) -> List[Dict]:
        """Get recommendations based on meal history"""
        frequency_data = self.get_recipe_frequency()
        recipes_df = self.google_client.get_recipe_data()
        
        if recipes_df.empty:
            return []
        
        recommendations = []
        
        # Get recipes that haven't been made recently but were popular
        for _, recipe in recipes_df.iterrows():
            recipe_id = str(recipe.get('recipe_id', ''))
            freq_data = frequency_data.get(recipe_id)
            
            if freq_data:
                days_since = (datetime.now() - freq_data['last_made']).days
                times_made = freq_data['times_made']
                
                # Recommend if it was popular but not made recently
                if times_made >= 2 and days_since > (Config.COOLDOWN_WEEKS * 7):
                    recommendations.append({
                        'recipe_id': recipe_id,
                        'name': recipe.get('name', ''),
                        'times_made': times_made,
                        'days_since_last': days_since,
                        'frequency_score': freq_data['frequency_score'],
                        'recommendation_reason': f"Popular recipe ({times_made} times), hasn't been made in {days_since} days"
                    })
        
        # Sort by frequency score
        recommendations.sort(key=lambda x: x['frequency_score'], reverse=True)
        
        return recommendations[:10]  # Top 10 recommendations
    
    def generate_meal_report(self) -> Dict[str, Any]:
        """Generate a comprehensive meal history report"""
        recent_meals = self.get_recent_meals(8)  # Last 8 weeks
        frequency_data = self.get_recipe_frequency()
        recommendations = self.get_meal_recommendations()
        
        report = {
            'report_generated': datetime.now().isoformat(),
            'total_meals_tracked': len(recent_meals),
            'unique_recipes_used': len(frequency_data),
            'most_popular_recipes': sorted(
                frequency_data.values(),
                key=lambda x: x['times_made'],
                reverse=True
            )[:5],
            'recommendations': recommendations[:5],
            'meal_variety_score': self._calculate_variety_score(frequency_data),
            'recent_meals_summary': self._summarize_recent_meals(recent_meals)
        }
        
        return report
    
    def _calculate_variety_score(self, frequency_data: Dict) -> float:
        """Calculate how varied the meal selection has been"""
        if not frequency_data:
            return 0.0
        
        total_meals = sum(data['times_made'] for data in frequency_data.values())
        unique_recipes = len(frequency_data)
        
        if total_meals == 0:
            return 0.0
        
        # Higher score for more unique recipes relative to total meals
        variety_score = (unique_recipes / total_meals) * 100
        
        return min(100.0, variety_score)
    
    def _summarize_recent_meals(self, recent_meals: pd.DataFrame) -> Dict[str, Any]:
        """Summarize recent meal patterns"""
        if recent_meals.empty:
            return {'total_meals': 0}
        
        # Group by cuisine type if available
        cuisine_counts = {}
        meal_type_counts = recent_meals['meal_type'].value_counts().to_dict()
        
        # Get most recent week's meals
        last_week = recent_meals[recent_meals['date'] >= datetime.now() - timedelta(weeks=1)]
        
        return {
            'total_meals': len(recent_meals),
            'meal_type_distribution': meal_type_counts,
            'last_week_meals': len(last_week),
            'most_recent_meal': {
                'date': recent_meals.iloc[0]['date'].strftime('%Y-%m-%d') if not recent_meals.empty else None,
                'name': recent_meals.iloc[0]['recipe_name'] if not recent_meals.empty else None,
                'meal_type': recent_meals.iloc[0]['meal_type'] if not recent_meals.empty else None
            }
        }