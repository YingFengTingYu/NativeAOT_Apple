import unittest

from check_guides import examples


class GuideTests(unittest.TestCase):
    def test_only_marked_programs_publish(self):
        code = '```csharp\nConsole.WriteLine("示例");\n```\n'
        text = code + '<!-- visionos-guide Reading -->\n' + code + code
        self.assertEqual(examples(text), {'Reading': 'Console.WriteLine("示例");\n'})

    def test_invalid_or_ambiguous_guide_fails(self):
        sample = '<!-- visionos-guide Test -->\n```csharp\nreturn 0;\n```\n'
        for text in ('', sample.replace('Test', '../Test'), sample.replace('csharp', 'swift'),
                     sample.rstrip('`\n'), sample + sample.replace('Test', 'TEST')):
            with self.assertRaises(ValueError):
                examples(text)
