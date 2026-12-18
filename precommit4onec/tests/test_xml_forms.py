"""Regression tests for form identity repair, with real XML namespaces and exact bytes."""
from pathlib import Path
import codecs
import re
import unittest
import xml.etree.ElementTree as ET
import test_bsl_scope as scope

NS = 'http://v8.1c.ru/8.3/xcf/logform'


def form(items='', extra='', base='', newline='\n'):
    text = (f'<?xml version="1.0" encoding="UTF-8"?>\n<Form xmlns="{NS}" version="2.20">\n'
            '<AutoCommandBar name="КоманднаяПанель" id="-1"/>\n'
            f'<ChildItems>{items}</ChildItems>\n{extra}\n{base}</Form>')
    return text.replace('\n', newline)


def field(name, ident, contents=''):
    return f'<InputField name="{name}" id="{ident}">{contents}</InputField>\n'


class XMLFormTests(unittest.TestCase):
    def setUp(self):
        self.fixture = scope.ScopeTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.fixture.settings['ОтключенныеСценарии'] = []

    def put(self, text, path='cf/Documents/Vendor/Forms/Form/Ext/Form.xml', bom=True):
        return self.fixture.put(path, text, bom)

    def run_rule(self, ok=True):
        result = self.fixture.run_rules(['КорректировкаXMLФорм'])
        if ok:
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout)
        return result

    def ids(self, file):
        root = ET.fromstring(file.read_bytes())
        return {n.attrib['name']: int(n.attrib['id']) for n in root.findall(f'{{{NS}}}ChildItems/{{{NS}}}InputField')}

    def test_vendor_id_is_preserved_in_both_orders(self):
        for own_first in (True, False):
            with self.subTest(own_first=own_first):
                items = [field('Vendor', 17), field('Мечел_Own', 17)]
                if own_first:
                    items.reverse()
                file = self.put(form(''.join(items), newline='\r\n'))
                original = file.read_bytes()
                self.run_rule()
                self.assertEqual(self.ids(file), {'Vendor': 17, 'Мечел_Own': 18})
                expected = original.replace('name="Мечел_Own" id="17"'.encode(), 'name="Мечел_Own" id="18"'.encode())
                self.assertEqual(file.read_bytes(), expected)
                self.run_rule()
                self.assertEqual(file.read_bytes(), expected)

    def test_common_command_button_and_tooltip_are_owned_by_command_reference(self):
        own = ('<Button name="ОбщаяКомандаМечел_TechnicalUsers" id="319">'
               '<CommandName>CommonCommand.Мечел_TechnicalUsers</CommandName>'
               '<ExtendedTooltip name="ОбщаяКомандаМечел_TechnicalUsersTooltip" id="320"/></Button>')
        vendor = '<UsualGroup name="VendorGroup" id="319"><ExtendedTooltip name="VendorTooltip" id="320"/></UsualGroup>'
        for items in [own+vendor, vendor+own]:
            file = self.put(form(items, newline='\r\n'))
            before = file.read_bytes()
            self.run_rule()
            expected = before.replace('name="ОбщаяКомандаМечел_TechnicalUsers" id="319"'.encode(),
                                      'name="ОбщаяКомандаМечел_TechnicalUsers" id="321"'.encode())
            expected = expected.replace('name="ОбщаяКомандаМечел_TechnicalUsersTooltip" id="320"'.encode(),
                                        'name="ОбщаяКомандаМечел_TechnicalUsersTooltip" id="322"'.encode())
            self.assertEqual(file.read_bytes(), expected)
            self.run_rule()
            self.assertEqual(file.read_bytes(), expected)

    def test_invalid_common_command_reference_does_not_grant_ownership(self):
        for ref in ['CommonCommand.Vendor', 'CommonCommand.VendorМечелTest', 'Other.Мечел_Test',
                    'CommonCommand.Мечел_Test.Extra', 'CommonCommand', 'CommonCommand.']:
            with self.subTest(ref=ref):
                own = f'<Button name="VendorButton" id="17"><CommandName>{ref}</CommandName></Button>'
                file = self.put(form(field('Vendor',17)+own,
                                     '<Commands><Command name="Мечел_Marker" id="1"/></Commands>'))
                before = file.read_bytes()
                self.run_rule(ok=False)
                self.assertEqual(file.read_bytes(),before)

    def test_foreign_namespace_command_does_not_grant_ownership(self):
        own = '<Button name="VendorButton" id="17"><CommandName xmlns="urn:other">CommonCommand.Мечел_Test</CommandName></Button>'
        file = self.put(form(field('Vendor',17)+own))
        before = file.read_bytes()
        self.run_rule(ok=False)
        self.assertEqual(file.read_bytes(),before)

    def test_embedded_underscored_xml_prefix_repairs_only_own_tooltip(self):
        for prefix in ['Мечел_', 'юк_', 'мп_']:
            with self.subTest(prefix=prefix):
                name = 'Форма'+prefix+'ЗаполнитьДатуППСРасширеннаяПодсказка'
                vendor = '<LabelDecoration name="КОформлению" id="375"/>'
                button = f'<Button name="Форма{prefix}ЗаполнитьДатуППС" id="374"><ExtendedTooltip name="{name}" id="375"/></Button>'
                source = form(vendor+button, newline='\r\n')
                file = self.put(source)
                before = file.read_bytes()
                self.run_rule()
                expected = before.replace(f'name="{name}" id="375"'.encode(), f'name="{name}" id="376"'.encode())
                self.assertEqual(file.read_bytes(),expected)
                self.run_rule()
                self.assertEqual(file.read_bytes(),expected)

    def test_xml_prefix_without_trailing_underscore_is_start_only(self):
        self.fixture.settings['ОбластьОбработки']['ПрефиксыСобственныхОбъектов'] = ['Мечел']
        source = form(field('Vendor',17)+field('ФормаМечелTest',17), '<Commands><Command name="Мечел_Marker" id="1"/></Commands>')
        file = self.put(source)
        before = file.read_bytes()
        self.run_rule(ok=False)
        self.assertEqual(file.read_bytes(),before)

    def test_independent_collections_and_attribute_columns(self):
        extra = ('<Attributes><Attribute name="Data" id="1"><Columns><Column name="One" id="1"/></Columns></Attribute>'
                 '<Attribute name="Data2" id="2"><Columns><Column name="One" id="1"/></Columns></Attribute></Attributes>'
                 '<Commands><Command name="Save" id="1"/></Commands>'
                 '<Parameters><Parameter name="Param" id="1"/></Parameters>')
        file = self.put(form(field('Vendor', 1), extra))
        before = file.read_bytes()
        self.run_rule()
        self.assertEqual(before, file.read_bytes())

    def test_two_vendor_duplicates_fail_without_writing(self):
        file = self.put(form(field('VendorA', 17) + field('VendorB', 17) + field('Мечел_Own', 18)))
        before = file.read_bytes()
        result = self.run_rule(ok=False)
        self.assertIn('вендора', result.stdout)
        self.assertEqual(before, file.read_bytes())

    def test_unknown_numeric_link_aborts_entire_plan(self):
        file = self.put(form(field('Vendor', 17) + field('Мечел_Own', 17), '<LinkItem>17</LinkItem>'))
        before = file.read_bytes()
        self.run_rule(ok=False)
        self.assertEqual(before, file.read_bytes())

    def test_numeric_property_and_name_links_are_not_replaced(self):
        source = form(field('Vendor', 17) + field('Мечел_Own', 17, '<Width>17</Width><DataPath>Data</DataPath><CommandName>Form.Command.Save</CommandName>'))
        file = self.put(source)
        self.run_rule()
        self.assertEqual(file.read_bytes(), codecs.BOM_UTF8 + source.replace('name="Мечел_Own" id="17"', 'name="Мечел_Own" id="18"').encode())

    def test_base_form_is_unchanged_and_has_priority(self):
        base = '<BaseForm><ChildItems>' + field('Vendor', 17) + '</ChildItems></BaseForm>\n'
        source = form(field('Vendor', 17) + field('Custom', 17), base=base)
        file = self.put(source, 'cfe/Extension/Documents/Vendor/Forms/Мечел_Form/Ext/Form.xml')
        self.run_rule()
        self.assertEqual(self.ids(file), {'Vendor': 17, 'Custom': 18})
        self.assertIn(base.encode(), file.read_bytes())

    def test_current_identity_is_not_restored_from_snapshot_by_name(self):
        base = '<BaseForm><ChildItems>' + field('Vendor', 17) + '</ChildItems></BaseForm>'
        file = self.put(form(field('Vendor', 18) + field('Custom', 17), base=base), 'cf/CommonForms/Мечел_Form/Ext/Form.xml')
        before = file.read_bytes()
        self.run_rule()
        self.assertEqual(self.ids(file), {'Vendor': 18, 'Custom': 17})
        self.assertEqual(file.read_bytes(), before)

    def test_invalid_base_duplicate_aborts(self):
        base = '<BaseForm><ChildItems>' + field('Vendor', 17) + field('Other', 17) + '</ChildItems></BaseForm>'
        file = self.put(form(field('Vendor', 17) + field('Мечел_Own', 17), base=base))
        before = file.read_bytes()
        self.run_rule(ok=False)
        self.assertEqual(before, file.read_bytes())

    def test_distinct_current_ids_make_snapshot_collision_a_warning(self):
        def group(group_id, table_id):
            return (f'<UsualGroup name="Parent" id="{group_id}"><ChildItems>'
                    f'<Table name="Details" id="{table_id}"/></ChildItems></UsualGroup>')
        base = '<BaseForm><ChildItems>' + group(3000, 3000) + '</ChildItems></BaseForm>'
        file = self.put(form(group(2128, 2149), base=base), 'cf/Documents/Vendor/Forms/Мечел_Form/Ext/Form.xml')
        before = file.read_bytes()
        result = self.run_rule()
        self.assertEqual(before, file.read_bytes())
        self.assertIn('База|Элементы|3000', result.stdout)
        html = (self.fixture.repo / 'precommit4onec-report.html').read_text(encoding='utf-8')
        self.assertIn('entry warning', html)
        self.assertNotIn('entry error', html)

    def test_equivalent_snapshot_attributes_with_different_ids_warn(self):
        first = '<Attribute name="Объект" id="1000001"><MainAttribute>true</MainAttribute></Attribute>'
        current = first.replace('1000001', '1000034')
        base = '<BaseForm><Attributes>' + first + current + '</Attributes></BaseForm>'
        file = self.put(form(field('Мечел_Own', 1), '<Attributes>' + current + '</Attributes>', base=base))
        before = file.read_bytes()
        result = self.run_rule()
        self.assertIn('В снимке реквизиты отличаются только ID', result.stdout)
        self.assertEqual(before, file.read_bytes())

    def test_moved_borrowed_item_retains_vendor_identity(self):
        base = '<BaseForm><ChildItems>' + field('Vendor', 17) + '</ChildItems></BaseForm>'
        items = '<UsualGroup name="Мечел_Group" id="4"><ChildItems>' + field('Vendor', 17) + '</ChildItems></UsualGroup>' + field('Custom', 17)
        file = self.put(form(items, base=base))
        self.run_rule()
        tree = ET.fromstring(file.read_bytes())
        self.assertEqual(tree.find(f'.//{{{NS}}}InputField[@name="Vendor"]').attrib['id'], '17')
        self.assertEqual(self.ids(file)['Custom'], 18)

    def test_numeric_link_cannot_start_pointing_to_new_id(self):
        file = self.put(form(field('Vendor', 17) + field('Мечел_Own', 17), '<LinkItem>018</LinkItem>'))
        before = file.read_bytes()
        self.run_rule(ok=False)
        self.assertEqual(before, file.read_bytes())

    def test_foreign_namespace_ids_are_not_form_elements(self):
        source = form(field('Vendor', 17) + field('Мечел_Own', 17),
                      '<Data xmlns:t="urn:other"><t:Object name="Payload" id="7"/><t:Object name="OtherPayload" id="7"/></Data>')
        file = self.put(source)
        self.run_rule()
        self.assertEqual(file.read_bytes(), codecs.BOM_UTF8 + source.replace('name="Мечел_Own" id="17"', 'name="Мечел_Own" id="18"').encode())

    def test_all_changes_are_cancelled_for_ambiguous_attribute(self):
        source = form(field('Vendor', 17) + field('Мечел_Own', 17), '<Link ref="017"/>')
        file = self.put(source)
        before = file.read_bytes()
        self.run_rule(ok=False)
        self.assertEqual(file.read_bytes(), before)

    def test_unknown_namespace_cannot_bypass_reference_guard(self):
        source = form(field('Vendor', 17) + field('Мечел_Own', 17), '<t:Width xmlns:t="urn:other">17</t:Width>')
        file = self.put(source)
        before = file.read_bytes()
        self.run_rule(ok=False)
        self.assertEqual(file.read_bytes(), before)

    def test_column_conflicts_are_local_to_attribute(self):
        extra = ('<Attributes><Attribute name="Data" id="1"><Columns>'
                 '<Column name="Vendor" id="1"/><Column name="мп_Own" id="1"/></Columns></Attribute>'
                 '<Attribute name="Other" id="2"><Columns><Column name="Vendor" id="1"/></Columns></Attribute></Attributes>')
        file = self.put(form(field('VendorField', 1), extra))
        self.run_rule()
        tree = ET.fromstring(file.read_bytes())
        columns = tree.findall(f'.//{{{NS}}}Column')
        self.assertEqual([n.attrib['id'] for n in columns], ['1', '2', '1'])

    def test_owned_form_can_repair_unprefixed_items(self):
        file = self.put(form(field('B', 17) + field('A', 17)), 'cf/CommonForms/Мечел_Form/Ext/Form.xml')
        self.run_rule()
        self.assertEqual(self.ids(file), {'A': 17, 'B': 18})

    def test_own_nested_form_and_companion_items(self):
        items = ('<UsualGroup name="Мечел_Group" id="5"><ChildItems>' + field('Unprefixed', 17) + '</ChildItems></UsualGroup>' + field('Vendor', 17))
        file = self.put(form(items))
        self.run_rule()
        tree = ET.fromstring(file.read_bytes())
        self.assertEqual(tree.find(f'.//{{{NS}}}InputField[@name="Unprefixed"]').attrib['id'], '18')
        self.assertEqual(self.ids(file)['Vendor'], 17)

    def test_comments_cdata_quotes_and_multiline_attributes(self):
        own = "<InputField\n name='юк_Own'\n id = '17'><Title><![CDATA[<x id=\"17\"/>]]></Title></InputField>"
        source = form('<!-- <InputField name="Ignored" id="17"/> -->' + field('Vendor', 17) + own)
        file = self.put(source, bom=False)
        self.run_rule()
        self.assertEqual(file.read_bytes(), source.replace("id = '17'", "id = '18'").encode())

    def test_duplicate_subtrees_explain_exact_and_id_only_copies(self):
        for second,expected in [('<UsualGroup name="Мечел_Copy" id="17"><Title>A</Title></UsualGroup>','полностью одинаковые XML-блоки'),
                                ('<UsualGroup name="Мечел_Copy" id="18"><Title>A</Title></UsualGroup>','совпадают после исключения атрибутов id'),
                                ('<UsualGroup name="Мечел_Copy" id="18"><Title>B</Title></UsualGroup>','содержимое XML-блоков различается'),
                                ('<UsualGroup name="Мечел_Copy" id="18"><Title><![CDATA[id="18"]]></Title></UsualGroup>','содержимое XML-блоков различается')]:
            with self.subTest(expected=expected):
                first='<UsualGroup name="Мечел_Copy" id="17"><Title>A</Title></UsualGroup>'
                if '<![CDATA[' in second:
                    first='<UsualGroup name="Мечел_Copy" id="17"><Title><![CDATA[id="17"]]></Title></UsualGroup>'
                file=self.put(form(first+second));before=file.read_bytes()
                result=self.run_rule(ok=False)
                self.assertIn(expected,result.stdout)
                self.assertIn('Перенумерация ID не устранит повтор имени',result.stdout)
                self.assertIn('вручную оставьте один согласованный блок',result.stdout)
                html=(self.fixture.repo/'precommit4onec-report.html').read_text(encoding='utf-8')
                self.assertIn(expected,html)
                self.assertEqual(before,file.read_bytes())

    def test_duplicate_names_fail_without_writing(self):
        file = self.put(form(field('Мечел_Same', 17) + field('Мечел_Same', 18)))
        before = file.read_bytes()
        self.run_rule(ok=False)
        self.assertEqual(before, file.read_bytes())

    def test_malformed_xml_and_dtd_fail_without_writing(self):
        for text in ('<Form><ChildItems></Form>', '<!DOCTYPE Form [<!ENTITY t "17">]><Form/>'):
            file = self.put(text, 'cf/CommonForms/Мечел_Form/Ext/Form.xml')
            before = file.read_bytes()
            self.run_rule(ok=False)
            self.assertEqual(before, file.read_bytes())

    def test_edt_base_file_is_read_only(self):
        def edt(items):
            return '<form:Form xmlns:form="http://g5.v8.1c.ru/v8/dt/form">' + items + '</form:Form>'
        def item(name, ident):
            return f'<items><name>{name}</name><id>{ident}</id></items>'
        path = 'cfe/Extension/Documents/Vendor/Forms/Мечел_Form/'
        base = self.put(edt(item('Vendor', 17)), path + 'BaseForm/Form.form')
        file = self.put(edt(item('Vendor', 17) + item('Our', 17)), path + 'Form.form')
        before = base.read_bytes()
        self.run_rule()
        self.assertEqual(before, base.read_bytes())
        self.assertIn(b'<name>Our</name><id>18</id>', file.read_bytes())

    def test_additional_columns_belong_to_their_table(self):
        extra = ('<Attributes><Attribute name="Объект" id="1"><Columns>'
                 '<AdditionalColumns table="Объект.Материалы"><Column name="ТипНоменклатуры" id="1"/></AdditionalColumns>'
                 '<AdditionalColumns table="Объект.Мечел_Комиссия"><Column name="ТипНоменклатуры" id="1"/></AdditionalColumns>'
                 '</Columns></Attribute></Attributes>')
        file = self.put(form(field('Мечел_Field', 1), extra))
        before = file.read_bytes()
        self.run_rule()
        self.assertEqual(file.read_bytes(), before)

    def test_conflict_reports_both_lines_paths_and_base_context(self):
        base = '<BaseForm>\n<Attributes>\n<Attribute name="A" id="1000001"/>\n<Attribute name="B" id="1000001"/>\n</Attributes>\n</BaseForm>'
        source = form(field('Мечел_Field', 1), base=base, newline='\r\n')
        file = self.put(source)
        result = self.run_rule(ok=False)
        html = (self.fixture.repo/'precommit4onec-report.html').read_text(encoding='utf-8')
        for name in ['A', 'B']:
            line = next(i for i, s in enumerate(source.splitlines(), 1) if f'name="{name}"' in s)
            self.assertIn(f'строка {line}, столбец 1', result.stdout)
            self.assertIn(f"/BaseForm/Attributes/Attribute[@name='{name}']", result.stdout)
            self.assertIn(f'строка {line}', html)
        self.assertIn('снимок BaseForm', result.stdout)
        self.assertEqual(file.read_bytes(), codecs.BOM_UTF8+source.encode())

    def test_additional_column_collision_is_repaired_only_in_same_table(self):
        extra = ('<Attributes><Attribute name="Data" id="1"><Columns>'
                 '<AdditionalColumns table="Data.One"><Column name="Vendor" id="1"/><Column name="Мечел_Own" id="1"/></AdditionalColumns>'
                 '<AdditionalColumns table="Data.Two"><Column name="Vendor" id="1"/></AdditionalColumns>'
                 '</Columns></Attribute></Attributes>')
        source = form(field('Мечел_Field', 1), extra)
        file = self.put(source)
        self.run_rule()
        self.assertEqual(file.read_bytes(), codecs.BOM_UTF8+source.replace('name="Мечел_Own" id="1"', 'name="Мечел_Own" id="2"').encode())

    def test_user_order_form_is_byte_identical(self):
        original = scope.ROOT.parent/'Form.xml'
        if not original.exists():
            self.skipTest('User sample not available')
        file = self.put(original.read_text(encoding='utf-8-sig'))
        file.write_bytes(original.read_bytes())
        self.run_rule()
        self.assertEqual(file.read_bytes(), original.read_bytes())

    def test_identical_base_subtrees_warn_without_rewriting_snapshot(self):
        item = '<Attribute name="Data" id="17"><Columns><Column name="One" id="1"/></Columns></Attribute>'
        base = '<BaseForm><Attributes>'+item+item+'</Attributes></BaseForm>'
        file = self.put(form(field('Мечел_Own', 1), base=base))
        before = file.read_bytes()
        result = self.run_rule()
        self.assertIn('точные копии', result.stdout)
        self.assertEqual(file.read_bytes(), before)
        html = (self.fixture.repo/'precommit4onec-report.html').read_text(encoding='utf-8')
        self.assertIn('entry warning', html)
        self.assertNotIn('entry error', html)

    def test_different_base_properties_still_fail(self):
        base = '<BaseForm><Attributes><Attribute name="Data" id="17"><Title>A</Title></Attribute><Attribute name="Data" id="17"><Title>B</Title></Attribute></Attributes></BaseForm>'
        file = self.put(form(field('Мечел_Own', 1), base=base))
        before = file.read_bytes()
        self.run_rule(ok=False)
        self.assertEqual(file.read_bytes(), before)

    def test_current_type_and_id_are_not_replaced_by_snapshot(self):
        base = '<BaseForm><ChildItems><LabelField name="Vendor" id="17"/></ChildItems></BaseForm>'
        file = self.put(form(field('Vendor', 18), base=base))
        before = file.read_bytes()
        self.run_rule()
        self.assertEqual(file.read_bytes(), before)

    def test_identical_base_does_not_prevent_current_collision_repair(self):
        item = field('Vendor', 17)
        base = '<BaseForm><ChildItems>'+item+item+'</ChildItems></BaseForm>'
        file = self.put(form(field('Vendor', 17)+field('Мечел_Own', 17), base=base))
        before = file.read_bytes()
        self.run_rule()
        self.assertEqual(file.read_bytes(), before.replace('name="Мечел_Own" id="17"'.encode(), 'name="Мечел_Own" id="18"'.encode()))
        self.run_rule()
        self.assertEqual(self.ids(file), {'Vendor':17,'Мечел_Own':18})

    def test_user_extension_preserves_base_and_changes_only_conflicting_ids(self):
        original = scope.ROOT.parent/'ФормаРасш/Form.xml'
        if not original.exists():
            self.skipTest('User extension sample not available')
        file = self.put('', 'cfe/Mechel/Documents/Vendor/Forms/Form/Ext/Form.xml')
        before = original.read_bytes()
        file.write_bytes(before)
        self.run_rule()
        after = file.read_bytes()
        self.assertNotEqual(before, after)
        self.assertEqual(before[before.index(b'<BaseForm '):], after[after.index(b'<BaseForm '):])
        self.assertEqual(re.sub(rb' id="[0-9]+"', b' id="ID"',before), re.sub(rb' id="[0-9]+"', b' id="ID"',after))
        tree = ET.fromstring(after)
        nodes = tree.find(f'{{{NS}}}ChildItems').iter()
        ids = [n.attrib['id'] for n in nodes if 'id' in n.attrib and 'name' in n.attrib]
        self.assertEqual(len(ids),len(set(ids)))
        self.run_rule()
        self.assertEqual(after,file.read_bytes())

    def test_real_exported_forms_are_byte_identical(self):
        root = scope.ROOT.parent / 'ПрикладныеНастройки/src/cf'
        forms = list(root.rglob('Form.xml'))
        if not forms:
            self.skipTest('Local real exports are not available')
        snapshots = {}
        for number, original in enumerate(forms[:7]):
            target = self.fixture.repo / 'src/cf/CommonForms' / f'Мечел_Test{number}' / 'Ext/Form.xml'
            target.parent.mkdir(parents=True, exist_ok=True)
            snapshots[target] = original.read_bytes()
            target.write_bytes(snapshots[target])
        self.run_rule()
        self.assertEqual(snapshots, {file: file.read_bytes() for file in snapshots})


if __name__ == '__main__':
    unittest.main(verbosity=2)
