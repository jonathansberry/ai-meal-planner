import requests
from bs4 import BeautifulSoup
import json
import re
import hashlib
import os
from datetime import datetime
from typing import Dict, List, Optional
from urllib.parse import urlparse
import openai
import anthropic
from .config import Config

class RecipeParser:
    """AI-powered recipe parser that extracts ingredients from web pages"""

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        })

        # Initialize AI client
        if Config.OPENAI_API_KEY:
            openai.api_key = Config.OPENAI_API_KEY
            self.ai_client = openai
            self.ai_provider = "openai"
        elif Config.ANTHROPIC_API_KEY:
            self.ai_client = anthropic.Anthropic(api_key=Config.ANTHROPIC_API_KEY)
            self.ai_provider = "anthropic"
        else:
            raise ValueError("Either OpenAI or Anthropic API key required for recipe parsing")

    def parse_recipe(self, url: str) -> Optional[Dict]:
        """Parse a recipe URL using AI to extract structured data"""
        try:
            # Fetch web page content
            response = self.session.get(url, timeout=10)
            response.raise_for_status()

            soup = BeautifulSoup(response.content, 'html.parser')

            # Extract clean text content
            recipe_text = self._extract_recipe_text(soup)
            if not recipe_text:
                return None

            # Use AI to parse the recipe
            return self._ai_parse_recipe(recipe_text, url)

        except Exception as e:
            print(f"Error parsing recipe {url}: {e}")
            return None

    def parse_recipe_txt(self, file_path: str) -> Optional[Dict]:
        """Parse a recipe from a text file using AI to extract structured data"""
        try:
            # If it's just a filename, look in the recipes folder
            if not os.path.dirname(file_path):
                recipes_dir = os.path.join(os.getcwd(), 'recipes')
                file_path = os.path.join(recipes_dir, file_path)

            # Check if file exists
            if not os.path.isfile(file_path):
                print(f"Recipe file not found: {file_path}")
                if not os.path.dirname(file_path):
                    print("💡 Tip: Place recipe files in the 'recipes/' folder")
                return None

            # Read the text file
            with open(file_path, 'r', encoding='utf-8') as f:
                recipe_text = f.read()

            if not recipe_text.strip():
                print(f"Recipe file {file_path} is empty")
                return None

            print(f"📄 Reading recipe from: {file_path}")

            # Use AI to parse the recipe text
            return self._ai_parse_recipe(recipe_text, file_path)

        except Exception as e:
            print(f"Error parsing recipe file {file_path}: {e}")
            return None

    def _extract_recipe_text(self, soup: BeautifulSoup) -> str:
        """Extract recipe text from HTML, focusing on recipe content"""

        # Remove unwanted elements
        for element in soup(['script', 'style', 'nav', 'footer', 'header', 'aside']):
            element.decompose()

        # Try to find recipe-specific content first
        recipe_selectors = [
            '[itemtype*="Recipe"]',
            '.recipe',
            '.recipe-card',
            '.recipe-content',
            '#recipe',
            'article',
            '.entry-content',
            '.post-content'
        ]

        recipe_content = None
        for selector in recipe_selectors:
            recipe_content = soup.select_one(selector)
            if recipe_content:
                break

        # If no specific recipe content found, use main content
        if not recipe_content:
            recipe_content = soup.find('main') or soup.find('body')

        if not recipe_content:
            return ""

        # Extract text while preserving structure
        text = recipe_content.get_text(separator='\n', strip=True)

        # Clean up the text
        lines = []
        for line in text.split('\n'):
            line = line.strip()
            # Skip very short lines, likely navigation or ads
            if len(line) > 3:
                lines.append(line)

        return '\n'.join(lines)

    def _ai_parse_recipe(self, recipe_text: str, url: str) -> Optional[Dict]:
        """Use AI to parse recipe text into structured data"""

        prompt = f"""
Parse the following recipe text and extract structured data. Return a JSON object with this exact structure:

{{
    "name": "Recipe name",
    "ingredients": [
        {{
            "quantity": "numeric amount only (e.g., '2', '1/2', '200', '1-2')",
            "unit": "unit of measurement extracted from quantity (e.g., 'g', 'kg', 'cups', 'tbsp', 'lbs', 'oz', 'ml', 'l', 'large', 'medium', 'cloves', 'sprigs') or empty string if none",
            "name": "ingredient name (normalized, e.g., 'yellow onions' -> 'onions')",
            "prep": "preparation method (e.g., 'diced', 'chopped', 'minced') or empty string",
            "category": "one of: 'Produce', 'Meat & Seafood', 'Dairy & Eggs', 'Refrigerated', 'Pantry & Dry Goods', 'Frozen', 'Bakery', 'Other'"
        }}
    ],
    "instructions": ["step 1", "step 2", "..."],
    "prep_time": number or null,
    "cook_time": number or null,
    "total_time": number or null,
    "servings": number or null,
    "cuisine_type": "cuisine type (e.g., 'Italian', 'Mexican', 'American', 'Asian', 'Mediterranean') or null",
    "meal_type": "one of: 'breakfast', 'lunch', 'dinner', 'snack', 'dessert' or null",
    "difficulty": "one of: 'easy', 'medium', 'hard' or null",
    "dietary_tags": ["vegetarian", "vegan", "gluten-free", "dairy-free", "keto", "low-carb", "healthy"] (include all that apply, empty array if none)
}}

Guidelines:
- Normalize ingredient names (remove brand names, simplify descriptions)
- Convert time expressions to minutes (e.g., "1 hour 30 minutes" -> 90)
- Handle ranges in quantities (e.g., "2-3 cups" -> "2-3")
- IMPORTANT: For takeaways, meals out, or other meals without ingredients, return an empty ingredients array []
- IMPORTANT: Separate quantity and unit properly:
  * "200g flour" -> quantity: "200", unit: "g"
  * "2 tbsp olive oil" -> quantity: "2", unit: "tbsp"
  * "1 large onion" -> quantity: "1", unit: "large"
  * "3 cloves garlic" -> quantity: "3", unit: "cloves"
  * "handful of herbs" -> quantity: "1", unit: "handful"
- Standardize units: use "g" not "grams", "ml" not "milliliters", "tbsp" not "tablespoons"
- Categorize ingredients logically for shopping
- Extract only actual cooking steps for instructions
- Be generous with prep descriptions (diced, chopped, sliced, etc.)
- Assess difficulty based on technique complexity, number of steps, and special equipment needed
- Identify dietary tags by analyzing ingredients and cooking methods
- Determine meal type based on typical serving time and ingredients

Recipe text:
{recipe_text}
"""

        try:
            if self.ai_provider == "openai":
                response = self.ai_client.chat.completions.create(
                    model=Config.OPENAI_RECIPE_MODEL,
                    messages=[
                        {"role": "system", "content": "You are a expert recipe parser. Always return valid JSON."},
                        {"role": "user", "content": prompt}
                    ],
                    temperature=0.1,
                    max_tokens=2000
                )
                ai_response = response.choices[0].message.content.strip()

            elif self.ai_provider == "anthropic":
                response = self.ai_client.messages.create(
                    model=Config.ANTHROPIC_RECIPE_MODEL,
                    max_tokens=2000,
                    temperature=0.1,
                    messages=[
                        {"role": "user", "content": f"You are a expert recipe parser. Always return valid JSON.\n\n{prompt}"}
                    ]
                )
                ai_response = response.content[0].text.strip()

            else:
                raise ValueError(f"Unsupported AI provider: {self.ai_provider}")

            # Extract JSON from response using regex to handle any formatting
            json_match = re.search(r'\{.*\}', ai_response, re.DOTALL)
            if json_match:
                ai_response = json_match.group(0)
            else:
                ai_response = ai_response.strip()

            try:
                parsed_recipe = json.loads(ai_response)
            except json.JSONDecodeError as e:
                print(f"JSON parsing error: {e}")
                print(f"AI response: {ai_response}")
                return None

            # Add URL and generated metadata
            parsed_recipe['url'] = url
            parsed_recipe['recipe_id'] = self._generate_recipe_id(parsed_recipe['name'], url)

            # Add default values for Google Sheets compatibility
            parsed_recipe['family_rating'] = None
            parsed_recipe['last_made'] = None
            parsed_recipe['times_made'] = 0
            parsed_recipe['notes'] = ""

            # Convert dietary_tags to comma-separated string for Google Sheets
            if parsed_recipe.get('dietary_tags'):
                parsed_recipe['dietary_tags'] = ', '.join(parsed_recipe['dietary_tags'])
            else:
                parsed_recipe['dietary_tags'] = ""

            # Cache ingredients as JSON string for Google Sheets
            parsed_recipe['ingredients_cached'] = json.dumps(parsed_recipe['ingredients'])

            # Validate required fields (ingredients can be empty for takeaways/meals out)
            if not parsed_recipe.get('name'):
                return None

            return parsed_recipe

        except Exception as e:
            print(f"Error in AI parsing: {e}")
            return None

    def _generate_recipe_id(self, recipe_name: str, url: str) -> str:
        """Generate a unique recipe ID based on name and URL"""
        # Create a hash from the URL to ensure uniqueness
        url_hash = hashlib.md5(url.encode()).hexdigest()[:8]

        # Clean up recipe name for ID
        clean_name = re.sub(r'[^a-zA-Z0-9\s]', '', recipe_name)
        clean_name = re.sub(r'\s+', '_', clean_name.strip().lower())

        # Limit length and combine
        clean_name = clean_name[:20]
        return f"{clean_name}_{url_hash}"

    def prepare_for_google_sheets(self, parsed_recipe: Dict) -> List:
        """Convert parsed recipe to row format for Google Sheets Recipe Master"""
        return [
            parsed_recipe.get('recipe_id', ''),
            parsed_recipe.get('name', ''),
            parsed_recipe.get('url', ''),
            parsed_recipe.get('cuisine_type', ''),
            parsed_recipe.get('meal_type', ''),
            parsed_recipe.get('prep_time', ''),
            parsed_recipe.get('cook_time', ''),
            parsed_recipe.get('servings', ''),
            parsed_recipe.get('dietary_tags', ''),
            parsed_recipe.get('difficulty', ''),
            parsed_recipe.get('family_rating', ''),
            parsed_recipe.get('last_made', ''),
            parsed_recipe.get('times_made', 0),
            parsed_recipe.get('notes', ''),
            parsed_recipe.get('ingredients_cached', '')
        ]

    def scale_recipe(self, recipe: Dict, target_servings: int) -> Dict:
        """Scale recipe ingredients for different serving sizes"""
        if not recipe.get('servings') or recipe['servings'] <= 0:
            # Can't scale without original serving size
            return recipe

        scale_factor = target_servings / recipe['servings']
        scaled_recipe = recipe.copy()
        scaled_recipe['servings'] = target_servings

        scaled_ingredients = []
        for ingredient in recipe['ingredients']:
            scaled_ingredient = ingredient.copy()

            # Scale quantity if it's numeric
            quantity = ingredient.get('quantity', '')
            if quantity:
                scaled_quantity = self._scale_quantity(quantity, scale_factor)
                scaled_ingredient['quantity'] = scaled_quantity

            scaled_ingredients.append(scaled_ingredient)

        scaled_recipe['ingredients'] = scaled_ingredients
        return scaled_recipe

    def _scale_quantity(self, quantity: str, scale_factor: float) -> str:
        """Scale a quantity string by the given factor"""
        if not quantity or quantity.lower() in ['to taste', 'as needed', 'optional']:
            return quantity

        # Handle ranges (e.g., "2-3" -> "4-6")
        if '-' in quantity:
            parts = quantity.split('-')
            if len(parts) == 2:
                try:
                    low = float(parts[0].strip()) * scale_factor
                    high = float(parts[1].strip()) * scale_factor
                    return f"{self._format_scaled_number(low)}-{self._format_scaled_number(high)}"
                except ValueError:
                    return quantity

        # Handle fractions and decimals
        try:
            # Handle mixed numbers (e.g., "1 1/2")
            if ' ' in quantity:
                parts = quantity.split()
                if len(parts) == 2 and '/' in parts[1]:
                    whole = float(parts[0])
                    frac_parts = parts[1].split('/')
                    fraction = float(frac_parts[0]) / float(frac_parts[1])
                    total = (whole + fraction) * scale_factor
                    return self._format_scaled_number(total)

            # Handle simple fractions (e.g., "1/2")
            if '/' in quantity:
                parts = quantity.split('/')
                if len(parts) == 2:
                    num = float(parts[0]) * scale_factor
                    den = float(parts[1])
                    return self._format_scaled_number(num / den)

            # Handle decimal numbers
            scaled = float(quantity) * scale_factor
            return self._format_scaled_number(scaled)

        except ValueError:
            return quantity

    def _format_scaled_number(self, number: float) -> str:
        """Format a scaled number to a reasonable precision"""
        # Round to reasonable precision
        if number >= 10:
            return str(round(number))
        elif number >= 1:
            return f"{number:.1f}".rstrip('0').rstrip('.')
        else:
            # For small numbers, use fractions when appropriate
            if abs(number - 0.5) < 0.1:
                return "1/2"
            elif abs(number - 0.25) < 0.05:
                return "1/4"
            elif abs(number - 0.75) < 0.05:
                return "3/4"
            elif abs(number - 0.33) < 0.05:
                return "1/3"
            elif abs(number - 0.67) < 0.05:
                return "2/3"
            else:
                return f"{number:.2f}".rstrip('0').rstrip('.')
