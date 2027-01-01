#/usr/bin/env python

"""A simple Kanban board application using Flask and SQLLite"""

import re
from flask import Flask, send_from_directory, request
from flask.json import jsonify
from sqlalchemy.orm.exc import UnmappedInstanceError

from database import db
import cards

HEX_COLOR_PATTERN = re.compile(r'^#[0-9a-fA-F]{6}$')
MAX_CARD_TEXT_LENGTH = 120


def error_response(message, status_code):
    """Return a standardized JSON error response"""
    return jsonify({'error': message}), status_code


def create_app(test_config=None):
    """Create a new instance of the flask app"""
    app = Flask(__name__)
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///kanban.db'
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    app.config['kanban.columns'] = ['To Do', 'Doing', 'Done']

    if test_config:
        app.config.update(test_config)

    db.init_app(app)
    app.app_context().push()
    db.create_all()

    @app.route('/')
    def index():
        """Serve the main index page"""
        return send_from_directory('static', 'index.html')

    @app.route('/static/<path:path>')
    def static_file(path):
        """Serve files from the static directory"""
        return send_from_directory('static', path)

    @app.route('/cards')
    def get_cards():
        """Get an order list of cards"""
        return jsonify(cards.all_cards())

    @app.route('/columns')
    def get_columns():
        """Get all valid columns"""
        return jsonify(app.config.get('kanban.columns'))

    @app.route('/card', methods=['POST'])
    def create_card():
        """Create a new card"""
        valid_columns = app.config.get('kanban.columns', [])
        text = request.form.get('text')
        column = request.form.get('column', valid_columns[0] if valid_columns else None)
        color = request.form.get('color', None)

        if not isinstance(text, str) or not text.strip():
            return error_response('Card text cannot be empty.', 400)
        if len(text.strip()) > MAX_CARD_TEXT_LENGTH:
            return error_response(
                f'Card text cannot exceed {MAX_CARD_TEXT_LENGTH} characters.', 400
            )
        if column not in valid_columns:
            return error_response(f"Invalid column name: '{column}'.", 400)
        if color is not None and not HEX_COLOR_PATTERN.fullmatch(color):
            return error_response('Color must be in #RRGGBB format.', 400)

        try:
            cards.create_card(
                text=text.strip(),
                column=column,
                color=color,
            )
        except ValueError as err:
            return error_response(str(err), 400)
        except LookupError as err:
            return error_response(str(err), 404)

        return 'Success'

    @app.route('/card/reorder', methods=['POST'])
    def order_cards():
        """Reorder cards by moving a single card

        The JSON payload should have a 'card' and 'before' attributes where card is
        the card ID to move and before is the card id it should be moved in front
        of. For example:

          {
            "card": 3,
            "before": 5,
          }

        "before" may also be "all" or null to move the card to the beginning or end
        of the list.
        """
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return error_response('Request body must be a valid JSON object.', 400)

        if 'card' not in payload or payload['card'] is None:
            return error_response("Missing required field: 'card'.", 400)

        if isinstance(payload['card'], bool) or not isinstance(payload['card'], int):
            return error_response("Field 'card' must be an integer card ID.", 400)

        before = payload.get('before')
        if before is not None and before != 'all' and (
            isinstance(before, bool) or not isinstance(before, int)
        ):
            return error_response(
                "Field 'before' must be an integer ID, 'all', or null.", 400
            )

        try:
            cards.order_cards(payload)
        except (ValueError, KeyError) as err:
            return error_response(str(err), 400)
        except (LookupError, StopIteration) as err:
            message = str(err) if isinstance(err, LookupError) else 'Card not found.'
            return error_response(message, 404)

        return 'Success'

    @app.route('/card/<int:card_id>', methods=['PUT'])
    def update_card(card_id):
        """Update an existing card, the JSON payload may be partial"""
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict) or not payload:
            return error_response('Request body must be a non-empty JSON object.', 400)

        valid_columns = app.config.get('kanban.columns', [])

        if 'text' in payload:
            text = payload['text']
            if not isinstance(text, str) or not text.strip():
                return error_response('Card text cannot be empty.', 400)
            if len(text.strip()) > MAX_CARD_TEXT_LENGTH:
                return error_response(
                    f'Card text cannot exceed {MAX_CARD_TEXT_LENGTH} characters.', 400
                )
            payload['text'] = text.strip()

        if 'column' in payload and payload['column'] not in valid_columns:
            return error_response(f"Invalid column name: '{payload['column']}'.", 400)

        if 'color' in payload:
            color = payload['color']
            if not isinstance(color, str) or not HEX_COLOR_PATTERN.fullmatch(color):
                return error_response('Color must be in #RRGGBB format.', 400)

        try:
            cards.update_card(card_id, payload, valid_columns)
        except ValueError as err:
            return error_response(str(err), 400)
        except (LookupError, AttributeError) as err:
            message = (
                str(err) if isinstance(err, LookupError) else f'Card {card_id} not found.'
            )
            return error_response(message, 404)
        except Exception as err:
            if 'Invalid column' in str(err):
                return error_response(str(err), 400)
            return error_response('Unexpected server error.', 500)

        return 'Success'

    @app.route('/card/<int:card_id>', methods=['DELETE'])
    def delete_card(card_id):
        """Delete a card by ID"""
        try:
            cards.delete_card(card_id)
        except ValueError as err:
            return error_response(str(err), 400)
        except (LookupError, UnmappedInstanceError) as err:
            message = (
                str(err) if isinstance(err, LookupError) else f'Card {card_id} not found.'
            )
            return error_response(message, 404)

        return 'Success'

    return app


if __name__ == '__main__':
    create_app().run(debug=True)
