import io
import json
import unittest
from unittest.mock import patch

from anki_notion_sync import anki, card_from_page
from card_formatting import render_answer, render_front


class CardFormattingTests(unittest.TestCase):
    def test_front_bolds_exact_phrases_and_escapes_code(self):
        self.assertEqual(
            render_front('What does docker exec -it <container_id> do?', 'docker exec -it <container_id>'),
            'What does <strong>docker exec -it &lt;container_id&gt;</strong> do?',
        )
        self.assertEqual(render_front('processes and process', 'process'),
                         'processes and <strong>process</strong>')

    def test_multiline_question_keeps_choices_on_separate_lines(self):
        self.assertEqual(render_front('Which item?\nA. First\nB. Second'),
                         'Which item?<div style="text-align:left; margin-top:0.75em"><div>A. First</div><div>B. Second</div></div>')
        self.assertEqual(render_front('Which item? A. First | B. Second'),
                         'Which item?<div style="text-align:left; margin-top:0.75em"><div>A. First</div><div>B. Second</div></div>')

    def test_answer_renders_bold_and_both_list_types(self):
        rich = [
            {'plain_text': 'Steps:\n1. ', 'annotations': {'bold': False}},
            {'plain_text': 'Prepare', 'annotations': {'bold': True}},
            {'plain_text': ',\n2. Run <test>.\n- Review;', 'annotations': {'bold': False}},
        ]
        result = render_answer(rich)
        self.assertIn('<ol><li><strong>Prepare</strong>,</li><li>Run &lt;test&gt;.</li></ol>', result)
        self.assertIn('<ul><li>Review;</li></ul>', result)
        self.assertIn('style="text-align:left"', result)

    def test_fraction_and_fallback_survive_the_anki_json_request(self):
        fallback = ('CPI = EV ÷ AC. CPI = Cost Performance Index; EV = Earned Value; AC = Actual Cost. '
                    'CPI below 1 indicates over budget; above 1 indicates under budget; 1 indicates on track.')
        equation = r'\[\text{Cost performance index} = \frac{\text{Earned value}}{\text{Actual cost}}\]'
        page = {'id': '12345678-1234-1234-1234-123456789abc', 'properties': {
            'Question': {'type': 'title', 'title': [{'plain_text': 'What is CPI?'}]},
            'Answer': {'type': 'rich_text', 'rich_text': [{'plain_text': fallback + '\n\n' + equation}]},
            'Class': {'type': 'rich_text', 'rich_text': [{'plain_text': 'comp307(402)'}]},
            'Week': {'type': 'rich_text', 'rich_text': [{'plain_text': 'W14'}]},
        }}
        card = card_from_page(page)
        note = {'fields': {'Front': card['front'], 'Back': card['back']}}

        with patch('anki_notion_sync.urllib.request.urlopen',
                   return_value=io.BytesIO(b'{"result":123,"error":null}')) as urlopen:
            anki('addNote', {'note': note})

        wire_body = urlopen.call_args.args[0].data
        self.assertIn(rb'\\frac', wire_body)
        back = json.loads(wire_body)['params']['note']['fields']['Back']
        self.assertEqual(back, f'<div style="text-align:left"><p>{fallback}</p><br><p>{equation}</p></div>')

    def test_multiple_equations_keep_comparison_and_percent_commands(self):
        answer = 'Over budget means CPI < 1. The threshold is 100%.\n'
        first = r'\[\text{CPI} < 1\]'
        second = r'\[\text{Threshold} = 100\%\]'
        result = render_answer([{'plain_text': answer + first + '\n' + second}])

        self.assertEqual(result, '<div style="text-align:left">'
                         '<p>Over budget means CPI &lt; 1. The threshold is 100%.</p>'
                         r'<p>\[\text{CPI} &lt; 1\]</p>' f'<p>{second}</p></div>')

    def test_multiline_equation_keeps_commands_across_formatted_segments(self):
        rich = [
            {'plain_text': 'Schedule variance', 'annotations': {'bold': True}},
            {'plain_text': ' is earned value minus planned value.\n\\'},
            {'plain_text': '[\\text{Schedule variance}\n- \\te', 'annotations': {'bold': True}},
            {'text': {'content': 'xt{Example}\\', 'link': {'url': 'https://example.com'}}},
            {'plain_text': ']\n- Follow up.'},
        ]

        self.assertEqual(render_answer(rich), '<div style="text-align:left">'
                         '<p><strong>Schedule variance</strong> is earned value minus planned value.</p>'
                         '<p>\\[\\text{Schedule variance}\n- \\text{Example}\\]</p>'
                         '<ul><li>Follow up.</li></ul></div>')

    def test_importer_keeps_ordinary_answer_formatting_by_week(self):
        def page(week):
            return {'id': '12345678-1234-1234-1234-123456789abc', 'properties': {
                'Question': {'type': 'title', 'title': [{'plain_text': 'What is a process?'}]},
                'Answer': {'type': 'rich_text', 'rich_text': [{'plain_text': '- First,\n- second.', 'annotations': {'bold': False}}]},
                'Class': {'type': 'rich_text', 'rich_text': [{'plain_text': 'comp309'}]},
                'Week': {'type': 'rich_text', 'rich_text': [{'plain_text': week}]},
                'Front Emphasis': {'type': 'rich_text', 'rich_text': [{'plain_text': 'process'}]},
            }}
        for week in ('W6', 'W7', 'W8', 'W9'):
            self.assertIn('<ul>', card_from_page(page(week))['back'])
            self.assertIn('<strong>process</strong>', card_from_page(page(week))['front'])
        self.assertEqual(card_from_page(page('W14'))['back'], '- First,\n- second.')


if __name__ == '__main__':
    unittest.main()
