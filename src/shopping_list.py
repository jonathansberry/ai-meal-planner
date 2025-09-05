from typing import Dict, List, Optional, Any, Tuple
from collections import defaultdict
import re
import json
from .recipe_parser import RecipeParser
from .google_api import GoogleAPIClient
from .config import Config
import logging

class ShoppingListGenerator:
    """Generate consolidated shopping lists from meal plans"""

    def __init__(self):
        self.recipe_parser = RecipeParser()
        self.google_client = GoogleAPIClient()

    def generate_shopping_list(self, meal_plan: Dict) -> Tuple[Dict[str, List[Dict]], str]:
        """Generate consolidated shopping list from meal plan"""

        # Extract all ingredients from the meal plan
        all_ingredients = self._extract_ingredients_from_meal_plan(meal_plan)

        # Add staple ingredients
        staple_ingredients = self._get_staple_ingredients()
        all_ingredients.extend(staple_ingredients)

        # Consolidate similar ingredients
        consolidated_ingredients = self._consolidate_ingredients(all_ingredients)

        # Categorize ingredients for shopping organization
        categorized_list = self._categorize_ingredients(consolidated_ingredients)

        # Create Google Doc with the shopping list
        doc_id = self._create_shopping_list_document(
            categorized_list, meal_plan, all_ingredients
        )

        return categorized_list, doc_id

    def _extract_ingredients_from_meal_plan(self, meal_plan: Dict) -> List[Dict]:
        """Extract all ingredients from recipes in the meal plan"""
        all_ingredients = []

        for day, meals in meal_plan['meals'].items():
            if day in ['planning_notes', 'ingredient_synergies', 'prep_workflow']:
                continue

            for meal_type, meal_info in meals.items():
                recipe_url = meal_info.get('url', '')
                recipe_servings = meal_info.get('servings', Config.FAMILY_SIZE)
                recipe_name = meal_info.get('name', 'Unknown Recipe')

                # Get ingredients from cached data or parse recipe
                ingredients = self._get_recipe_ingredients(
                    recipe_url, recipe_servings, meal_info.get('ingredients_cached')
                )

                # Add context to each ingredient
                for ingredient in ingredients:
                    ingredient.update({
                        'recipe_name': recipe_name,
                        'day': day,
                        'meal_type': meal_type,
                        'target_servings': recipe_servings
                    })

                all_ingredients.extend(ingredients)

        return all_ingredients

    def _get_staple_ingredients(self) -> List[Dict]:
        """Get active staple ingredients from Google Sheets"""
        staple_ingredients = []

        try:
            staples = self.google_client.get_staple_ingredients()

            for staple in staples:
                staple_ingredients.append({
                    'name': staple['name'],
                    'quantity': staple['quantity'],
                    'unit': staple['unit'],
                    'category': staple['category'],
                    'recipe_name': 'Staple Item',
                    'day': 'weekly',
                    'meal_type': 'staple',
                    'target_servings': 1,
                    'is_staple': True
                })

        except Exception as e:
            print(f"Warning: Could not fetch staple ingredients: {e}")

        return staple_ingredients

    def _get_recipe_ingredients(self, recipe_url: str, target_servings: int,
                              cached_ingredients: Optional[str] = None) -> List[Dict]:
        """Get recipe ingredients, using cache or parsing URL"""

        # Try to use cached ingredients first
        if cached_ingredients:
            try:
                return json.loads(cached_ingredients)
            except (json.JSONDecodeError, KeyError):
                logging.exception("Error parsing cached ingredients")

        # Parse recipe from URL if no cache or cache failed
        if recipe_url:
            parsed_recipe = self.recipe_parser.parse_recipe(recipe_url)
            if parsed_recipe and parsed_recipe.get('ingredients'):
                # Scale recipe if needed
                if parsed_recipe.get('servings') and parsed_recipe['servings'] != target_servings:
                    scaled_recipe = self.recipe_parser.scale_recipe(parsed_recipe, target_servings)
                    return scaled_recipe['ingredients']

                return parsed_recipe['ingredients']

        # Return empty list if no ingredients found
        print(f"No ingredients found for recipe: {recipe_url}")
        return []

    def _consolidate_ingredients(self, ingredients: List[Dict]) -> List[Dict]:
        """Consolidate similar ingredients across recipes"""

        # Group ingredients by normalized name
        ingredient_groups = defaultdict(list)

        for ingredient in ingredients:
            normalized_name = self._normalize_ingredient_name(ingredient.get('name', ''))
            if normalized_name:
                ingredient_groups[normalized_name].append(ingredient)

        consolidated = []

        for normalized_name, ingredient_list in ingredient_groups.items():
            if len(ingredient_list) == 1:
                # Single ingredient, use as-is
                consolidated.append(ingredient_list[0])
            else:
                # Multiple ingredients, consolidate
                consolidated_ingredient = self._merge_ingredients(ingredient_list)
                consolidated.append(consolidated_ingredient)

        return consolidated

    def _normalize_ingredient_name(self, name: str) -> str:
        """Normalize ingredient names for consolidation"""
        if not name:
            return ""

        name = name.lower().strip()

        # Remove common descriptive words that don't affect ingredient identity
        words_to_remove = [
            'fresh', 'frozen', 'dried', 'organic', 'extra virgin', 'pure',
            'unsalted', 'salted', 'whole', 'ground', 'chopped', 'diced',
            'minced', 'sliced', 'large', 'medium', 'small', 'baby'
        ]

        for word in words_to_remove:
            name = re.sub(rf'\b{word}\b', '', name)

        # Clean up whitespace and punctuation
        name = re.sub(r'\s+', ' ', name).strip()
        name = re.sub(r'[,.]$', '', name)

        # Handle common ingredient variations
        substitutions = {
            'yellow onions': 'onions',
            'white onions': 'onions',
            'red onions': 'onions',
            'sweet onions': 'onions',
            'roma tomatoes': 'tomatoes',
            'cherry tomatoes': 'tomatoes',
            'plum tomatoes': 'tomatoes',
            'bell peppers': 'bell pepper',
            'green bell peppers': 'bell pepper',
            'red bell peppers': 'bell pepper',
            'chicken breast': 'chicken breasts',
            'chicken thighs': 'chicken thigh',
            'olive oil': 'olive oil',
            'vegetable oil': 'vegetable oil',
            'canola oil': 'vegetable oil'
        }

        for original, replacement in substitutions.items():
            if original in name:
                name = name.replace(original, replacement)

        return name.strip()

    def _merge_ingredients(self, ingredient_list: List[Dict]) -> Dict:
        """Merge multiple instances of the same ingredient"""

        # Use first ingredient as base
        base_ingredient = ingredient_list[0].copy()

        # Collect quantities to sum
        quantities = []
        units = []
        recipes_used = []

        for ingredient in ingredient_list:
            quantity = ingredient.get('quantity', '')
            unit = ingredient.get('unit', '')
            recipe_name = ingredient.get('recipe_name', '')

            if recipe_name:
                recipes_used.append(recipe_name)

            # Try to parse numeric quantities for summation
            numeric_qty = self._parse_numeric_quantity(quantity)
            if numeric_qty is not None:
                quantities.append(numeric_qty)
                units.append(unit)
            else:
                # Non-numeric quantities (e.g., "to taste")
                quantities.append(quantity)
                units.append(unit)

        # Consolidate quantities
        if all(isinstance(q, (int, float)) for q in quantities):
            # All numeric - sum them
            total_quantity = sum(quantities)
            most_common_unit = max(set(units), key=units.count) if units else ''

            base_ingredient.update({
                'quantity': self._format_consolidated_quantity(total_quantity),
                'unit': most_common_unit,
                'consolidated_from': len(ingredient_list),
                'used_in_recipes': list(set(recipes_used)),
                'notes': f"Consolidated from {len(ingredient_list)} recipes"
            })
        else:
            # Mixed numeric/non-numeric - just note consolidation
            base_ingredient.update({
                'quantity': f"{quantities[0]} (+ more)",
                'consolidated_from': len(ingredient_list),
                'used_in_recipes': list(set(recipes_used)),
                'notes': f"Check individual recipes - used in {len(ingredient_list)} dishes"
            })

        return base_ingredient

    def _parse_numeric_quantity(self, quantity: str) -> Optional[float]:
        """Parse quantity string to numeric value"""
        if not quantity or not isinstance(quantity, str):
            return None

        quantity = quantity.strip().lower()

        # Skip non-numeric quantities
        if quantity in ['to taste', 'as needed', 'optional', 'pinch', 'dash']:
            return None

        # Handle fractions
        if '/' in quantity:
            try:
                if ' ' in quantity:
                    # Mixed number like "1 1/2"
                    parts = quantity.split()
                    whole = float(parts[0])
                    frac_parts = parts[1].split('/')
                    fraction = float(frac_parts[0]) / float(frac_parts[1])
                    return whole + fraction
                else:
                    # Simple fraction like "1/2"
                    parts = quantity.split('/')
                    return float(parts[0]) / float(parts[1])
            except (ValueError, ZeroDivisionError, IndexError):
                pass

        # Handle ranges (use average)
        if '-' in quantity:
            try:
                parts = quantity.split('-')
                low = float(parts[0].strip())
                high = float(parts[1].strip())
                return (low + high) / 2
            except (ValueError, IndexError):
                pass

        # Handle simple numbers
        try:
            return float(quantity)
        except ValueError:
            return None

    def _format_consolidated_quantity(self, quantity: float) -> str:
        """Format consolidated quantity to reasonable precision"""
        if quantity >= 10:
            return str(round(quantity))
        elif quantity >= 1:
            return f"{quantity:.1f}".rstrip('0').rstrip('.')
        else:
            # Convert small decimals to fractions where appropriate
            if abs(quantity - 0.5) < 0.1:
                return "1/2"
            elif abs(quantity - 0.25) < 0.05:
                return "1/4"
            elif abs(quantity - 0.75) < 0.05:
                return "3/4"
            elif abs(quantity - 0.33) < 0.05:
                return "1/3"
            elif abs(quantity - 0.67) < 0.05:
                return "2/3"
            else:
                return f"{quantity:.2f}".rstrip('0').rstrip('.')

    def _categorize_ingredients(self, ingredients: List[Dict]) -> Dict[str, List[Dict]]:
        """Organize ingredients by shopping categories"""

        categories = {
            'Produce': [],
            'Meat & Seafood': [],
            'Dairy & Eggs': [],
            'Pantry & Dry Goods': [],
            'Refrigerated': [],
            'Frozen': [],
            'Bakery': [],
            'Other': []
        }

        for ingredient in ingredients:
            category = ingredient.get('category', 'Other')
            if category not in categories:
                category = 'Other'

            categories[category].append(ingredient)

        # Remove empty categories and sort items within categories
        return {
            category: sorted(items, key=lambda x: x.get('name', ''))
            for category, items in categories.items()
            if items
        }

    def _create_shopping_list_document(self, categorized_list: Dict,
                                     meal_plan: Dict, all_ingredients: List[Dict]) -> Optional[str]:
        """Create a formatted Google Doc with the shopping list"""

        try:
            week_start = meal_plan.get('week_start', 'Unknown')

            # Build document content
            content_parts = []

            # Header
            content_parts.append(f"SHOPPING LIST - Week of {week_start}\n")
            content_parts.append("=" * 50 + "\n\n")

            # Meal plan summary
            content_parts.append("MEAL PLAN SUMMARY:\n")
            for day, meals in meal_plan['meals'].items():
                if day in ['planning_notes', 'ingredient_synergies', 'prep_workflow']:
                    continue

                meal_names = []
                for meal_type, meal_info in meals.items():
                    name = meal_info.get('name', 'Unknown')
                    servings = meal_info.get('servings', Config.FAMILY_SIZE)
                    if servings != Config.FAMILY_SIZE:
                        name += f" (serves {servings})"
                    meal_names.append(f"{meal_type}: {name}")

                content_parts.append(f"{day.title()}: {', '.join(meal_names)}\n")

            content_parts.append(f"\nTotal ingredients consolidated: {len(all_ingredients)} → {sum(len(items) for items in categorized_list.values())}\n\n")

            # Shopping list by category
            for category, items in categorized_list.items():
                content_parts.append(f"{category.upper()}\n")

                for item in items:
                    name = item.get('name', 'Unknown item')

                    # Format just the ingredient name in bold (no quantities)
                    ingredient_text = f"**{name}**"

                    # Get recipe usage - check both consolidated and single usage
                    recipes = item.get('used_in_recipes', [])
                    if not recipes and item.get('recipe_name'):
                        # Single recipe usage
                        recipes = [item.get('recipe_name')]

                    # Add recipe usage information for all ingredients
                    if recipes:
                        recipe_list = ', '.join(recipes)
                        line = f"{ingredient_text} (for {recipe_list})"
                    else:
                        line = f"{ingredient_text}"

                    content_parts.append(line + "\n")

                content_parts.append("\n")

            # Add planning notes if available
            planning_notes = meal_plan['meals'].get('planning_notes')
            if planning_notes:
                content_parts.append("MEAL PLANNING NOTES:\n")
                content_parts.append(f"{planning_notes}\n\n")

            # Add ingredient synergies if available
            synergies = meal_plan['meals'].get('ingredient_synergies', [])
            if synergies:
                content_parts.append("INGREDIENT SYNERGIES:\n")
                for synergy in synergies:
                    content_parts.append(f"• {synergy}\n")
                content_parts.append("\n")

            # Add prep workflow if available
            prep_workflow = meal_plan['meals'].get('prep_workflow', [])
            if prep_workflow:
                content_parts.append("PREP WORKFLOW:\n")
                for step in prep_workflow:
                    content_parts.append(f"• {step}\n")

            # Create the document
            doc_content = "".join(content_parts)

            return self.google_client.create_shopping_list_doc_simple(
                doc_content, week_start
            )

        except Exception as e:
            print(f"Error creating shopping list document: {e}")
            return None
