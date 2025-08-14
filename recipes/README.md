# Custom Recipe Files

This folder contains text files for custom recipes that you create yourself.

## Usage

Create a `.txt` file with your recipe and add it using:

```bash
python main.py add-recipe my-recipe.txt
```

## Format

Use this simple text format for your recipes:

```
Name: Recipe Name
Cuisine: Italian/Asian/Mexican/etc
Servings: 4
Prep Time: 15 minutes  
Cook Time: 30 minutes
Difficulty: Easy/Medium/Hard
Meal Type: Breakfast/Lunch/Dinner
Dietary Tags: Vegetarian, Gluten-free, etc

Ingredients:
- 500g ingredient name
- 2 tbsp another ingredient
- 1 cup liquid ingredient

Instructions:
1. First step
2. Second step  
3. Continue...

Notes:
- Optional notes
- Serving suggestions
- Variations
```

## Tips

- Be specific with quantities and units (e.g., "2 tbsp" not "some")
- The AI will extract and structure the ingredients automatically
- You can use common abbreviations (tbsp, tsp, kg, g, etc.)
- Include prep and cook times for better meal planning
- Add dietary tags to help with filtering

## Example

See `example-recipe.txt` for a complete example of the format.