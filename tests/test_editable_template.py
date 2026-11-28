"""Marking the field references of card templates (src/editable_template.py)."""
import unittest

from tests import helpers  # noqa: F401
from editable_template import make_fields_editable

FIELDS = ["Front", "Back", "Reading", "Field's \"name\""]


def wrapped(ref: str, field: str) -> str:
    return (
        f'<span class="editableField" data-field="{field}" '
        f'style="display:inline-block;">{ref}</span>'
    )


class MakeFieldsEditableTest(unittest.TestCase):
    def test_wraps_field_references(self):
        self.assertEqual(
            make_fields_editable("<div>{{Front}}</div>{{Back}}", FIELDS),
            "<div>" + wrapped("{{Front}}", "Front") + "</div>" + wrapped("{{Back}}", "Back"),
        )

    def test_filters_edit_the_underlying_field(self):
        self.assertEqual(
            make_fields_editable("{{furigana:Reading}}", FIELDS),
            wrapped("{{furigana:Reading}}", "Reading"),
        )
        self.assertEqual(
            make_fields_editable("{{cloze:Front}}", FIELDS), wrapped("{{cloze:Front}}", "Front")
        )

    def test_tags_are_editable(self):
        self.assertEqual(make_fields_editable("{{Tags}}", FIELDS), wrapped("{{Tags}}", "Tags"))

    def test_special_and_unknown_fields_are_left_alone(self):
        for template in ("{{FrontSide}}", "{{Deck}}", "{{Subdeck}}", "{{Card}}", "{{CardFlag}}", "{{Missing}}"):
            self.assertEqual(make_fields_editable(template, FIELDS), template)

    def test_type_in_and_tts_references_are_left_alone(self):
        for template in ("{{type:Back}}", "{{type:cloze:Back}}", "{{tts en_US:Front}}"):
            self.assertEqual(make_fields_editable(template, FIELDS), template)

    def test_sections_are_kept(self):
        template = "{{#Back}}<b>{{Back}}</b>{{/Back}}{{^Front}}none{{/Front}}{{! comment }}"
        self.assertEqual(
            make_fields_editable(template, FIELDS),
            "{{#Back}}<b>" + wrapped("{{Back}}", "Back") + "</b>{{/Back}}{{^Front}}none{{/Front}}{{! comment }}",
        )

    def test_references_in_attributes_are_left_alone(self):
        template = '<img src="{{Front}}"><a href="https://x/?q={{Back}}" title=\'{{Front}}\'>{{Back}}</a>'
        self.assertEqual(
            make_fields_editable(template, FIELDS),
            '<img src="{{Front}}"><a href="https://x/?q={{Back}}" title=\'{{Front}}\'>'
            + wrapped("{{Back}}", "Back")
            + "</a>",
        )

    def test_scripts_styles_and_comments_are_left_alone(self):
        template = (
            '<script type="text/javascript">var w = "{{Front}}";</script>'
            "<style>.x::after { content: '{{Back}}'; }</style><!-- {{Front}} -->"
        )
        self.assertEqual(make_fields_editable(template, FIELDS), template)

    def test_field_names_are_escaped(self):
        self.assertEqual(
            make_fields_editable("{{Field's \"name\"}}", FIELDS),
            wrapped("{{Field's \"name\"}}", "Field&#x27;s &quot;name&quot;"),
        )

    def test_migaku_language_wrappers_become_editable_as_a_whole(self):
        div = '<div display-type="hover" class="wrapped-japanese">{{Reading}}</div>'
        self.assertEqual(
            make_fields_editable(div, FIELDS), wrapped(div, "Reading") + "<div></div>"
        )

    def test_generated_elements_are_wrapped_from_outside(self):
        # card scripts such as the readings and pitch accent add-on's parse the
        # element's content themselves; markup added inside breaks that
        div = '<div class="jrp-front" data-jrp-generate>{{Front}}</div>'
        self.assertEqual(
            make_fields_editable(div, FIELDS),
            '<span class="editableField" data-field="Front" style="display:block;">' + div + "</span>",
        )
        span = '<span data-jrp-generate="migaku"> {{Back}} </span>'
        self.assertEqual(make_fields_editable(span, FIELDS), wrapped(span, "Back"))

    def test_generated_elements_with_more_content_are_left_alone(self):
        for template in (
            "<div data-jrp-generate>{{Front}} - {{Back}}</div>",
            "<div data-jrp-generate><b>{{Front}}</b></div>",
            "<div data-jrp-generate><div>x</div>{{Front}}</div>",
            "<div data-jrp-generate>{{FrontSide}}</div>",
        ):
            with self.subTest(template=template):
                self.assertEqual(make_fields_editable(template, FIELDS), template)

    def test_fields_after_generated_elements_are_still_wrapped(self):
        self.assertEqual(
            make_fields_editable("<p data-jrp-generate><i>{{Front}}</i></p>{{Back}}", FIELDS),
            "<p data-jrp-generate><i>{{Front}}</i></p>" + wrapped("{{Back}}", "Back"),
        )

    def test_already_processed_templates_are_unchanged(self):
        once = make_fields_editable("{{Front}}", FIELDS)
        self.assertEqual(make_fields_editable(once, FIELDS), once)


if __name__ == "__main__":
    unittest.main()
