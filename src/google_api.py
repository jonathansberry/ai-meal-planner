import os
import json
from datetime import datetime
from typing import Dict, List, Optional, Any
from google.auth.transport.requests import Request
from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
import pandas as pd

from .config import Config

class GoogleAPIClient:
    """Google API client for managing Sheets and Docs operations"""
    
    def __init__(self):
        self.credentials = self._get_credentials()
        self.sheets_service = build('sheets', 'v4', credentials=self.credentials)
        self.docs_service = build('docs', 'v1', credentials=self.credentials)
        self.drive_service = build('drive', 'v3', credentials=self.credentials)
    
    def _get_credentials(self) -> Credentials:
        """Load Google API credentials"""
        if not os.path.exists(Config.GOOGLE_CREDENTIALS_PATH):
            raise FileNotFoundError(f"Google credentials file not found: {Config.GOOGLE_CREDENTIALS_PATH}")
        
        scopes = [
            'https://www.googleapis.com/auth/spreadsheets',
            'https://www.googleapis.com/auth/documents',
            'https://www.googleapis.com/auth/drive'
        ]
        
        credentials = Credentials.from_service_account_file(
            Config.GOOGLE_CREDENTIALS_PATH, scopes=scopes
        )
        return credentials
    
    def get_recipe_data(self) -> pd.DataFrame:
        """Fetch recipe data from Google Sheets"""
        try:
            sheet = self.sheets_service.spreadsheets()
            result = sheet.values().get(
                spreadsheetId=Config.RECIPE_SHEET_ID,
                range='Recipe Master!A:O'
            ).execute()
            
            values = result.get('values', [])
            if not values:
                return pd.DataFrame()
            
            # First row is headers
            headers = values[0]
            data = values[1:]
            
            df = pd.DataFrame(data, columns=headers)
            # Convert empty strings to None for proper data handling
            df = df.replace('', None)
            
            return df
            
        except HttpError as error:
            print(f"Error fetching recipe data: {error}")
            return pd.DataFrame()
    
    def get_meal_history(self) -> pd.DataFrame:
        """Fetch meal history from Google Sheets"""
        try:
            sheet = self.sheets_service.spreadsheets()
            result = sheet.values().get(
                spreadsheetId=Config.RECIPE_SHEET_ID,
                range='Meal History!A:F'
            ).execute()
            
            values = result.get('values', [])
            if not values:
                return pd.DataFrame()
            
            headers = values[0]
            data = values[1:]
            
            df = pd.DataFrame(data, columns=headers)
            df = df.replace('', None)
            
            # Convert date column to datetime
            if 'date' in df.columns and not df.empty:
                df['date'] = pd.to_datetime(df['date'], errors='coerce')
            
            return df
            
        except HttpError as error:
            print(f"Error fetching meal history: {error}")
            return pd.DataFrame()
    
    def get_family_preferences(self) -> Dict[str, Any]:
        """Fetch family preferences from Google Sheets"""
        try:
            sheet = self.sheets_service.spreadsheets()
            result = sheet.values().get(
                spreadsheetId=Config.RECIPE_SHEET_ID,
                range='Family Preferences!A:D'
            ).execute()
            
            values = result.get('values', [])
            if len(values) < 2:
                return {}
            
            preferences = {}
            for row in values[1:]:  # Skip header
                if len(row) >= 2:
                    pref_type = row[0]
                    value = row[1]
                    priority = row[2] if len(row) > 2 else 'medium'
                    notes = row[3] if len(row) > 3 else ''
                    
                    preferences[pref_type] = {
                        'value': value,
                        'priority': priority,
                        'notes': notes
                    }
            
            return preferences
            
        except HttpError as error:
            print(f"Error fetching preferences: {error}")
            return {}
    
    def add_meal_to_history(self, meal_entries: List[Dict[str, str]]) -> bool:
        """Add meal entries to history sheet"""
        try:
            values = []
            for entry in meal_entries:
                values.append([
                    entry['date'],
                    entry['meal_type'],
                    entry['recipe_id'],
                    entry['recipe_name'],
                    entry.get('family_feedback', ''),
                    entry.get('notes', '')
                ])
            
            body = {'values': values}
            
            sheet = self.sheets_service.spreadsheets()
            result = sheet.values().append(
                spreadsheetId=Config.RECIPE_SHEET_ID,
                range='Meal History!A:F',
                valueInputOption='RAW',
                body=body
            ).execute()
            
            return True
            
        except HttpError as error:
            print(f"Error adding to meal history: {error}")
            return False
    
    def clear_meal_history_for_dates(self, dates_to_clear: set) -> bool:
        """Clear meal history entries for specific dates"""
        try:
            # Get current meal history data
            sheet = self.sheets_service.spreadsheets()
            result = sheet.values().get(
                spreadsheetId=Config.RECIPE_SHEET_ID,
                range='Meal History!A:F'
            ).execute()
            
            values = result.get('values', [])
            if len(values) <= 1:  # Only headers or empty
                return True
                
            headers = values[0]
            data_rows = values[1:]
            
            # Find rows to keep (not in dates_to_clear)
            rows_to_keep = [headers]  # Always keep headers
            cleared_count = 0
            
            for row in data_rows:
                if len(row) > 0:  # Check if row has data
                    row_date = row[0] if len(row) > 0 else ""
                    if row_date not in dates_to_clear:
                        rows_to_keep.append(row)
                    else:
                        cleared_count += 1
            
            # Clear the entire range and rewrite with filtered data
            # First clear everything
            sheet.values().clear(
                spreadsheetId=Config.RECIPE_SHEET_ID,
                range='Meal History!A:F'
            ).execute()
            
            # Then write back the filtered data
            if len(rows_to_keep) > 1:  # More than just headers
                body = {'values': rows_to_keep}
                sheet.values().update(
                    spreadsheetId=Config.RECIPE_SHEET_ID,
                    range='Meal History!A:F',
                    valueInputOption='RAW',
                    body=body
                ).execute()
            else:
                # Just write headers
                body = {'values': [headers]}
                sheet.values().update(
                    spreadsheetId=Config.RECIPE_SHEET_ID,
                    range='Meal History!A1:F1',
                    valueInputOption='RAW',
                    body=body
                ).execute()
            
            print(f"🗑️  Removed {cleared_count} meal history entries")
            return True
            
        except HttpError as error:
            print(f"Error clearing meal history: {error}")
            return False
    
    def create_shopping_list_doc(self, shopping_list: Dict[str, List[Dict]], 
                                meal_plan: Dict[str, Dict], week_start: str) -> Optional[str]:
        """Create a Google Doc with the shopping list"""
        try:
            # Create document
            doc_title = f"Shopping List - Week of {week_start}"
            doc = {'title': doc_title}
            
            doc = self.docs_service.documents().create(body=doc).execute()
            doc_id = doc.get('documentId')
            
            # Build document content
            requests = self._build_shopping_list_content(shopping_list, meal_plan, week_start)
            
            # Apply formatting
            if requests:
                self.docs_service.documents().batchUpdate(
                    documentId=doc_id,
                    body={'requests': requests}
                ).execute()
            
            
            return doc_id
            
        except HttpError as error:
            print(f"Error creating shopping list: {error}")
            return None
    
    def _build_shopping_list_content(self, shopping_list: Dict, 
                                   meal_plan: Dict, week_start: str) -> List[Dict]:
        """Build the content structure for shopping list document"""
        requests = []
        
        # Title and meal plan summary
        content = f"SHOPPING LIST - Week of {week_start}\n\n"
        
        # Add meal plan summary
        content += "MEAL PLAN:\n"
        for day, meals in meal_plan.items():
            meal_names = [meal['name'] for meal in meals.values()]
            content += f"{day.title()}: {', '.join(meal_names)}\n"
        
        content += "\n"
        
        # Add shopping list by category
        for category, items in shopping_list.items():
            content += f"{category.upper()}\n"
            for item in items:
                quantity = f"{item['quantity']} {item['unit']}" if item['unit'] else item['quantity']
                content += f"☐ {quantity} {item['name']}\n"
            content += "\n"
        
        # Insert content
        requests.append({
            'insertText': {
                'location': {'index': 1},
                'text': content
            }
        })
        
        return requests
    
    def _build_interactive_shopping_list(self, content: str, week_start: str) -> List[Dict]:
        """Build shopping list with actual interactive checkboxes"""
        from datetime import datetime
        
        requests = []
        current_index = 1
        
        # Add header
        header_content = f"🛒 SHOPPING LIST - Week of {week_start}\nGenerated: {datetime.now().strftime('%Y-%m-%d %H:%M')}\n\n"
        
        # Insert header
        requests.append({
            'insertText': {
                'location': {'index': current_index},
                'text': header_content
            }
        })
        current_index += len(header_content)
        
        # Parse content and create checkboxes for shopping items
        lines = content.split('\n')
        
        for line in lines:
            line = line.strip()
            if not line:
                # Empty line
                requests.append({
                    'insertText': {
                        'location': {'index': current_index},
                        'text': '\n'
                    }
                })
                current_index += 1
                continue
            
            if line.startswith('**') and ('(for ' in line or line.endswith('**')):
                # This is a shopping item - create interactive checkbox with markdown formatting
                # Parse markdown and build text with formatting
                formatted_requests, text_length = self._parse_markdown_line(line, current_index)
                requests.extend(formatted_requests)
                
                # Apply checkbox formatting to the entire line
                requests.append({
                    'createParagraphBullets': {
                        'range': {
                            'startIndex': current_index,
                            'endIndex': current_index + text_length + 1
                        },
                        'bulletPreset': 'BULLET_CHECKBOX'
                    }
                })
                
                current_index += text_length + 1
                
            elif line.isupper() or line.endswith(':'):
                # This is a section header
                requests.append({
                    'insertText': {
                        'location': {'index': current_index},
                        'text': f'{line}\n'
                    }
                })
                
                # Make it bold
                text_length = len(line)
                requests.append({
                    'updateTextStyle': {
                        'range': {
                            'startIndex': current_index,
                            'endIndex': current_index + text_length
                        },
                        'textStyle': {
                            'bold': True,
                            'fontSize': {'magnitude': 12, 'unit': 'PT'}
                        },
                        'fields': 'bold,fontSize'
                    }
                })
                
                current_index += text_length + 1
                
            else:
                # Regular text line
                requests.append({
                    'insertText': {
                        'location': {'index': current_index},
                        'text': f'{line}\n'
                    }
                })
                current_index += len(line) + 1
        
        # Add separator
        separator = "\n--- End of Current List ---\n\n"
        requests.append({
            'insertText': {
                'location': {'index': current_index},
                'text': separator
            }
        })
        
        return requests
    
    def _parse_markdown_line(self, line: str, start_index: int) -> tuple:
        """Parse a line with markdown formatting and return requests + total length"""
        import re
        
        requests = []
        current_pos = start_index
        
        # Convert markdown to plain text and track bold sections
        plain_text = ""
        bold_sections = []
        
        # Find all **bold** sections
        parts = re.split(r'(\*\*.*?\*\*)', line)
        
        for part in parts:
            if part.startswith('**') and part.endswith('**'):
                # This is a bold section
                bold_text = part[2:-2]  # Remove ** markers
                bold_start = len(plain_text)
                plain_text += bold_text
                bold_end = len(plain_text)
                bold_sections.append((bold_start, bold_end))
            else:
                # Regular text
                plain_text += part
        
        # Insert the complete text
        requests.append({
            'insertText': {
                'location': {'index': current_pos},
                'text': f'{plain_text}\n'
            }
        })
        
        # Apply bold formatting to marked sections
        for bold_start, bold_end in bold_sections:
            requests.append({
                'updateTextStyle': {
                    'range': {
                        'startIndex': current_pos + bold_start,
                        'endIndex': current_pos + bold_end
                    },
                    'textStyle': {
                        'bold': True
                    },
                    'fields': 'bold'
                }
            })
        
        return requests, len(plain_text)
    
    def create_shopping_list_doc_simple(self, content: str, week_start: str) -> Optional[str]:
        """Create a Google Doc with interactive checkboxes for shopping list"""
        try:
            # Use pre-configured document instead of creating new one
            if not Config.SHOPPING_DOC_ID:
                print("Warning: No SHOPPING_DOC_ID configured, cannot create shopping list")
                return None
                
            doc_id = Config.SHOPPING_DOC_ID
            
            # Build requests for interactive checkboxes
            requests = self._build_interactive_shopping_list(content, week_start)
            
            # Update the document with shopping list content
            self.docs_service.documents().batchUpdate(
                documentId=doc_id,
                body={'requests': requests}
            ).execute()
            
            # Get shareable link
            doc_url = f"https://docs.google.com/document/d/{doc_id}/edit"
            print(f"Shopping list updated: {doc_url}")
            
            return doc_id
            
        except HttpError as error:
            print(f"Error creating shopping list: {error}")
            return None
    
    def _build_checkbox_shopping_list(self, content: str) -> List[Dict]:
        """Build shopping list with interactive checkboxes using Google Docs checklist format"""
        requests = []
        lines = content.split('\n')
        current_index = 1
        
        for line in lines:
            line = line.rstrip()
            
            if line.startswith('☐ '):
                # This is a shopping list item - create interactive checkbox
                item_text = line[2:]  # Remove ☐ symbol
                
                # Insert the item text
                requests.append({
                    'insertText': {
                        'location': {'index': current_index},
                        'text': f'{item_text}\n'
                    }
                })
                
                # Apply checklist bullet style to make it interactive
                text_length = len(item_text)
                requests.append({
                    'updateParagraphStyle': {
                        'range': {
                            'startIndex': current_index,
                            'endIndex': current_index + text_length + 1
                        },
                        'paragraphStyle': {
                            'namedStyleType': 'NORMAL_TEXT',
                            'bullet': {
                                'listId': '',
                                'nestingLevel': 0,
                                'textStyle': {
                                    'underline': False
                                }
                            }
                        },
                        'fields': 'namedStyleType,bullet'
                    }
                })
                
                # Create the checklist format
                requests.append({
                    'createNamedRange': {
                        'name': f'item_{current_index}',
                        'range': {
                            'startIndex': current_index,
                            'endIndex': current_index + text_length + 1
                        }
                    }
                })
                
                current_index += text_length + 1
                
            else:
                # Regular text line
                requests.append({
                    'insertText': {
                        'location': {'index': current_index},
                        'text': f'{line}\n'
                    }
                })
                
                # Apply formatting for headers
                if line and (line.isupper() or line.endswith(':')):
                    text_length = len(line)
                    requests.append({
                        'updateTextStyle': {
                            'range': {
                                'startIndex': current_index,
                                'endIndex': current_index + text_length
                            },
                            'textStyle': {
                                'bold': True,
                                'fontSize': {'magnitude': 14, 'unit': 'PT'}
                            },
                            'fields': 'bold,fontSize'
                        }
                    })
                
                current_index += len(line) + 1
        
        return requests
    
    def add_recipe_to_sheet(self, recipe_row: List) -> bool:
        """Add a recipe to the Recipe Master sheet"""
        try:
            body = {'values': [recipe_row]}
            
            sheet = self.sheets_service.spreadsheets()
            result = sheet.values().append(
                spreadsheetId=Config.RECIPE_SHEET_ID,
                range='Recipe Master!A:O',
                valueInputOption='RAW',
                body=body
            ).execute()
            
            return True
            
        except HttpError as error:
            print(f"Error adding recipe to sheet: {error}")
            return False
    
    def initialize_meal_planner_sheets(self) -> bool:
        """Initialize the Google Sheets with proper structure for meal planner"""
        try:
            # Get current sheet info
            sheet_metadata = self.sheets_service.spreadsheets().get(
                spreadsheetId=Config.RECIPE_SHEET_ID
            ).execute()
            
            existing_sheets = [sheet['properties']['title'] for sheet in sheet_metadata['sheets']]
            
            requests = []
            
            # Create Recipe Master sheet if it doesn't exist
            if 'Recipe Master' not in existing_sheets:
                requests.append({
                    'addSheet': {
                        'properties': {
                            'title': 'Recipe Master'
                        }
                    }
                })
            
            # Create Meal History sheet if it doesn't exist
            if 'Meal History' not in existing_sheets:
                requests.append({
                    'addSheet': {
                        'properties': {
                            'title': 'Meal History'
                        }
                    }
                })
            
            # Create Family Preferences sheet if it doesn't exist
            if 'Family Preferences' not in existing_sheets:
                requests.append({
                    'addSheet': {
                        'properties': {
                            'title': 'Family Preferences'
                        }
                    }
                })
            
            # Create Staple Ingredients sheet if it doesn't exist
            if 'Staple Ingredients' not in existing_sheets:
                requests.append({
                    'addSheet': {
                        'properties': {
                            'title': 'Staple Ingredients'
                        }
                    }
                })
            
            # Execute sheet creation if needed
            if requests:
                self.sheets_service.spreadsheets().batchUpdate(
                    spreadsheetId=Config.RECIPE_SHEET_ID,
                    body={'requests': requests}
                ).execute()
                print(f"✅ Created {len(requests)} missing sheet(s)")
            
            # Add headers to Recipe Master
            self._add_recipe_master_headers()
            
            # Add headers to Meal History
            self._add_meal_history_headers()
            
            # Add headers and sample data to Family Preferences
            self._add_family_preferences_headers()
            
            # Add headers to Staple Ingredients
            self._add_staple_ingredients_headers()
            
            return True
            
        except HttpError as error:
            print(f"Error initializing sheets: {error}")
            return False
    
    def _add_recipe_master_headers(self):
        """Add headers to Recipe Master sheet"""
        headers = [
            'recipe_id', 'name', 'url', 'cuisine_type', 'meal_type', 
            'prep_time', 'cook_time', 'servings', 'dietary_tags', 
            'difficulty', 'family_rating', 'last_made', 'times_made', 
            'notes', 'ingredients_cached'
        ]
        
        # Check if headers already exist
        try:
            result = self.sheets_service.spreadsheets().values().get(
                spreadsheetId=Config.RECIPE_SHEET_ID,
                range='Recipe Master!A1:O1'
            ).execute()
            
            if not result.get('values'):
                # Add headers
                self.sheets_service.spreadsheets().values().update(
                    spreadsheetId=Config.RECIPE_SHEET_ID,
                    range='Recipe Master!A1:O1',
                    valueInputOption='RAW',
                    body={'values': [headers]}
                ).execute()
                print("✅ Added Recipe Master headers")
        except:
            pass
    
    def _add_meal_history_headers(self):
        """Add headers to Meal History sheet"""
        headers = ['date', 'meal_type', 'recipe_id', 'recipe_name', 'family_feedback', 'notes']
        
        try:
            result = self.sheets_service.spreadsheets().values().get(
                spreadsheetId=Config.RECIPE_SHEET_ID,
                range='Meal History!A1:F1'
            ).execute()
            
            if not result.get('values'):
                self.sheets_service.spreadsheets().values().update(
                    spreadsheetId=Config.RECIPE_SHEET_ID,
                    range='Meal History!A1:F1',
                    valueInputOption='RAW',
                    body={'values': [headers]}
                ).execute()
                print("✅ Added Meal History headers")
        except:
            pass
    
    def _add_family_preferences_headers(self):
        """Add headers and sample data to Family Preferences sheet"""
        headers = ['preference_type', 'value', 'priority', 'notes']
        sample_data = [
            headers,
            ['dietary_restriction', 'none', 'medium', 'No specific restrictions'],
            ['favorite_cuisine', 'Italian', 'medium', 'Love pasta dishes'],
            ['family_size_default', '4', 'high', 'Default serving size']
        ]
        
        try:
            result = self.sheets_service.spreadsheets().values().get(
                spreadsheetId=Config.RECIPE_SHEET_ID,
                range='Family Preferences!A1:D4'
            ).execute()
            
            if not result.get('values'):
                self.sheets_service.spreadsheets().values().update(
                    spreadsheetId=Config.RECIPE_SHEET_ID,
                    range='Family Preferences!A1:D4',
                    valueInputOption='RAW',
                    body={'values': sample_data}
                ).execute()
                print("✅ Added Family Preferences headers and sample data")
        except:
            pass
    
    def _add_staple_ingredients_headers(self):
        """Add headers and sample data to Staple Ingredients sheet"""
        headers = ['name', 'category', 'quantity', 'unit', 'active']
        sample_data = [
            headers,
            ['milk', 'Dairy & Eggs', '1', 'gallon', 'TRUE'],
            ['bread', 'Bakery', '1', 'loaf', 'TRUE'],
            ['bananas', 'Produce', '1', 'bunch', 'TRUE'],
            ['eggs', 'Dairy & Eggs', '1', 'dozen', 'TRUE']
        ]
        
        try:
            result = self.sheets_service.spreadsheets().values().get(
                spreadsheetId=Config.RECIPE_SHEET_ID,
                range='Staple Ingredients!A1:E5'
            ).execute()
            
            if not result.get('values'):
                self.sheets_service.spreadsheets().values().update(
                    spreadsheetId=Config.RECIPE_SHEET_ID,
                    range='Staple Ingredients!A1:E5',
                    valueInputOption='RAW',
                    body={'values': sample_data}
                ).execute()
                print("✅ Added Staple Ingredients headers and sample data")
        except:
            pass
    
    def get_staple_ingredients(self) -> List[Dict[str, str]]:
        """Fetch active staple ingredients from Google Sheets"""
        try:
            sheet = self.sheets_service.spreadsheets()
            result = sheet.values().get(
                spreadsheetId=Config.RECIPE_SHEET_ID,
                range='Staple Ingredients!A:E'
            ).execute()
            
            values = result.get('values', [])
            if len(values) < 2:
                return []
            
            headers = values[0]
            staples = []
            
            for row in values[1:]:
                if len(row) >= 5 and row[4].upper() == 'TRUE':  # active column
                    staples.append({
                        'name': row[0],
                        'category': row[1],
                        'quantity': row[2],
                        'unit': row[3],
                        'active': row[4]
                    })
            
            return staples
            
        except HttpError as error:
            print(f"Error fetching staple ingredients: {error}")
            return []
    
    def add_staple_ingredient(self, name: str, category: str, quantity: str, unit: str, active: bool = True) -> bool:
        """Add a staple ingredient to the sheet"""
        try:
            row = [name, category, quantity, unit, str(active).upper()]
            body = {'values': [row]}
            
            sheet = self.sheets_service.spreadsheets()
            result = sheet.values().append(
                spreadsheetId=Config.RECIPE_SHEET_ID,
                range='Staple Ingredients!A:E',
                valueInputOption='RAW',
                body=body
            ).execute()
            
            return True
            
        except HttpError as error:
            print(f"Error adding staple ingredient: {error}")
            return False
    
    def update_staple_ingredient_status(self, name: str, active: bool) -> bool:
        """Update the active status of a staple ingredient"""
        try:
            # Get current data to find the row
            sheet = self.sheets_service.spreadsheets()
            result = sheet.values().get(
                spreadsheetId=Config.RECIPE_SHEET_ID,
                range='Staple Ingredients!A:E'
            ).execute()
            
            values = result.get('values', [])
            if len(values) < 2:
                return False
            
            # Find the row with matching name
            for i, row in enumerate(values[1:], start=2):  # start=2 for 1-indexed, skip header
                if len(row) >= 1 and row[0].lower() == name.lower():
                    # Update the active column (column E)
                    update_range = f'Staple Ingredients!E{i}'
                    sheet.values().update(
                        spreadsheetId=Config.RECIPE_SHEET_ID,
                        range=update_range,
                        valueInputOption='RAW',
                        body={'values': [[str(active).upper()]]}
                    ).execute()
                    return True
            
            return False  # Ingredient not found
            
        except HttpError as error:
            print(f"Error updating staple ingredient: {error}")
            return False