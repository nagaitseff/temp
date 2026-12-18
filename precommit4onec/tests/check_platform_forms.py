"""Optional round-trip with native 1C ibcmd in a newly created isolated database."""
import json
import os
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET
import test_bsl_scope as scope

ROOT = Path(__file__).resolve().parents[1]
IBCMD = os.environ.get('IBCMD', r'C:\Program Files\1cv8\8.3.27.2342\bin\ibcmd.exe')
NS = 'http://v8.1c.ru/8.3/xcf/logform'


def main():
    fixture = scope.ScopeTests()
    fixture.setUp()
    log = []
    try:
        def native(mode, command, *args):
            result = subprocess.run([IBCMD, mode, command,
                                     '--data=' + str(fixture.repo / 'server'),
                                     '--database-path=' + str(fixture.repo / 'database'), *args],
                                    capture_output=True, timeout=55)
            output = (result.stdout.decode('utf-8', errors='replace') + result.stderr.decode('utf-8', errors='replace')).replace('\r\n', '\n')
            log.append(f'{mode} {command}: exit {result.returncode}\n{output}')
            print(f'{mode} {command}: exit {result.returncode}', flush=True)
            if result.returncode:
                raise RuntimeError(output)

        native('infobase', 'create', '--create-database', '--locale=ru')
        source = fixture.repo / 'src'
        source.mkdir(exist_ok=True)
        native('config', 'export', str(source))
        configuration = source / 'Configuration.xml'
        config = configuration.read_text(encoding='utf-8-sig')
        registration = '<ChildObjects><CommonForm>XMLCheck</CommonForm></ChildObjects>'
        if '<ChildObjects/>' in config:
            config = config.replace('<ChildObjects/>', registration, 1)
        elif '</ChildObjects>' in config:
            config = config.replace('</ChildObjects>', '<CommonForm>XMLCheck</CommonForm></ChildObjects>', 1)
        else:
            raise RuntimeError('Cannot find configuration ChildObjects')
        configuration.write_text(config, encoding='utf-8-sig')
        samples = ROOT.parent / 'ПрикладныеНастройки/src/cf/CommonForms'
        sample_name = 'Мечел_СостояниеПрограммныхНастроек'
        meta = (samples / (sample_name + '.xml')).read_text(encoding='utf-8-sig').replace(sample_name, 'XMLCheck')
        (source / 'CommonForms').mkdir(exist_ok=True)
        (source / 'CommonForms/XMLCheck.xml').write_text(meta, encoding='utf-8-sig')
        template = (samples / sample_name / 'Ext/Form.xml').read_text(encoding='utf-8-sig')
        start = template.index('<Form ')
        header = template[:template.index('>', start) + 1]
        def control(name, data, ident, context, tooltip):
            return (f'<InputField name="{name}" id="{ident}"><DataPath>{data}</DataPath>'
                    f'<ContextMenu name="{name}ContextMenu" id="{context}"/>'
                    f'<ExtendedTooltip name="{name}Tooltip" id="{tooltip}"/></InputField>')
        def attribute(name, ident):
            return (f'<Attribute name="{name}" id="{ident}"><Type><v8:Type>xs:string</v8:Type>'
                    '<v8:StringQualifiers><v8:Length>0</v8:Length><v8:AllowedLength>Variable</v8:AllowedLength>'
                    '</v8:StringQualifiers></Type></Attribute>')
        contents = (header + '<AutoCommandBar name="КоманднаяПанель" id="-1"/><ChildItems>'
                    + control('Vendor', 'VendorData', 17, 18, 19)
                    + control('Мечел_Own', 'OurData', 22, 20, 21)
                    + '</ChildItems><Attributes>' + attribute('VendorData', 17) + attribute('OurData', 18)
                    + '</Attributes><Commands><Command name="VendorCommand" id="17"/></Commands></Form>')
        file = source / 'CommonForms/XMLCheck/Ext/Form.xml'
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(contents, encoding='utf-8-sig')
        native('config', 'import', str(source))
        original = file.read_bytes()
        file.write_bytes(original.replace('name="Мечел_Own" id="22"'.encode(), 'name="Мечел_Own" id="17"'.encode()))
        fixture.settings['ОтключенныеСценарии'] = []
        result = fixture.run_rules(['КорректировкаXMLФорм'])
        assert result.returncode == 0, result.stdout + result.stderr
        assert file.read_bytes() == original, 'Repair should restore the exact valid source'
        native('config', 'import', str(source))
        exported = fixture.repo / 'exported'
        exported.mkdir()
        native('config', 'export', str(exported))
        tree = ET.parse(exported / 'CommonForms/XMLCheck/Ext/Form.xml')
        fields = {n.attrib['name']: n for n in tree.findall(f'.//{{{NS}}}InputField')}
        assert fields['Vendor'].attrib['id'] == '17'
        assert fields['Мечел_Own'].attrib['id'] == '22'
        assert fields['Vendor'].findtext(f'{{{NS}}}DataPath') == 'VendorData'
        assert fields['Мечел_Own'].findtext(f'{{{NS}}}DataPath') == 'OurData'
        assert tree.find(f'.//{{{NS}}}Attribute[@name="VendorData"]').attrib['id'] == '17'
        assert tree.find(f'.//{{{NS}}}Command[@name="VendorCommand"]').attrib['id'] == '17'
        log.append('PASS: independent ID collections accepted by platform; duplicate repaired; form imported/exported; IDs and DataPath preserved.')
        print(log[-1], flush=True)
    finally:
        report = ROOT / 'dist/platform_forms_check.txt'
        report.parent.mkdir(exist_ok=True)
        report.write_text('\n'.join(log), encoding='utf-8', newline='\n')
        fixture.doCleanups()


if __name__ == '__main__':
    main()
