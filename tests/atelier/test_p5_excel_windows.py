"""Real Excel producer and Windows clipboard, followed by browser Ctrl+V.

Run separately: one visible browser and one isolated synthetic Excel instance.
No existing Excel process/workbook is attached to or closed.
"""
import json
import time
import pytest
from playwright.sync_api import sync_playwright
from test_p5_batch3_clipboard import app, save, tables, values  # noqa: F401
from test_phase5_sidebar_donnees import trame  # noqa: F401


@pytest.fixture(scope='module')
def navigateur():
    with sync_playwright() as pw:
        browser=pw.chromium.launch(channel='msedge',headless=False)
        yield browser
        browser.close()


def test_excel_windows_ctrl_c_ctrl_v_edit_save_f5(app,tmp_path):
    import psutil
    import pythoncom
    import win32com.client
    import win32clipboard
    import win32gui
    import win32process
    page,pid=app()
    previous_pids={p.pid for p in psutil.process_iter(['name']) if (p.info['name'] or '').lower()=='excel.exe'}
    pythoncom.CoInitialize()
    excel=None
    owned=False
    wb=None
    previous_clip=None
    clip_sequence=None
    try:
        try:previous_clip=pythoncom.OleGetClipboard()
        except pythoncom.com_error:pass
        excel=win32com.client.DispatchEx('Excel.Application')
        hwnd=int(excel.Hwnd)
        excel_pid=win32process.GetWindowThreadProcessId(hwnd)[1]
        if excel_pid in previous_pids:
            pytest.skip('TEST EXCEL REEL NON EXECUTE : impossible de garantir une instance Excel independante.')
        owned=True
        (tmp_path/'excel-owned.json').write_text(json.dumps({'pid':excel_pid,'created':psutil.Process(excel_pid).create_time()}),encoding='utf-8')
        excel.DisplayAlerts=False
        wb=excel.Workbooks.Add()
        sheet=wb.Worksheets(1)
        sheet.Range('A1:C4').Value2=(('Fonds','VL','Performance'),('FUND_A',105.25,.0435),('FUND_D',98.7,-.012),('FUND_E',101,0))
        decimal=str(excel.DecimalSeparator)
        sheet.Range('B2:B4').NumberFormatLocal='0'+decimal+'00'
        sheet.Range('C2:C4').NumberFormatLocal='0'+decimal+'00%'
        assert str(sheet.Range('B2').Text).replace(',','.')=='105.25'
        assert str(sheet.Range('C2').Text).replace(',','.')=='4.35%'
        sheet.Range('A1:C1').Font.Bold=True
        wb.SaveAs(str(tmp_path/'Excel-batch3.xlsx'),FileFormat=51)
        excel.Visible=True
        wb.Activate()
        sheet.Range('A1:C4').Select()
        copy_method='Excel SendKeys Ctrl+C'
        try:win32gui.SetForegroundWindow(hwnd)
        except Exception:pass
        if win32gui.GetForegroundWindow()==hwnd:
            excel.SendKeys('^c',True)
        else:
            # Native Excel clipboard production, without bypassing desktop focus
            # restrictions. This does not claim manual Ctrl+C was exercised.
            sheet.Range('A1:C4').Copy()
            copy_method='Excel Range.Copy COM (manual Ctrl+C not executed)'
        html_format=win32clipboard.RegisterClipboardFormat('HTML Format')
        deadline=time.monotonic()+5
        while not win32clipboard.IsClipboardFormatAvailable(html_format):
            if time.monotonic()>deadline:pytest.fail('Excel Ctrl+C ne fournit pas de presse-papiers HTML.')
            pythoncom.PumpWaitingMessages()
            time.sleep(.05)
        clip_sequence=win32clipboard.GetClipboardSequenceNumber()
        win32clipboard.OpenClipboard()
        try:
            copied_html=win32clipboard.GetClipboardData(html_format)
            if isinstance(copied_html,bytes):copied_html=copied_html.decode('utf-8',errors='replace')
            if 'Fonds' in copied_html and 'FUND_E' in copied_html:
                (tmp_path/'excel-clipboard.html').write_text(copied_html,encoding='utf-8')
        finally:win32clipboard.CloseClipboard()
        (tmp_path/'excel-source-values.json').write_text(json.dumps(list(sheet.Range('A1:C4').Value2),ensure_ascii=False),encoding='utf-8')
        page.bring_to_front()
        page.locator('.dm-workspace-canvas').click(position={'x':5,'y':5})
        page.keyboard.press('Control+v')
        page.wait_for_function('()=>__pasteEvents.length>0')
        assert page.evaluate('()=>__pasteEvents.at(-1).trusted')
        page.wait_for_selector('.dm-workspace-slide .dm-workspace-el--table')
        imported=tables(save(page,pid))[0]
        assert values(imported)==[['Fonds','VL','Performance'],['FUND_A',105.25,4.35],['FUND_D',98.7,-1.2],['FUND_E',101,0]]
        assert imported['style']['showHeader'] is False
        node=page.locator(f".dm-workspace-slide [data-dm-element-id='{imported['elementId']}']")
        assert node.locator('td[data-dm-row=r2][data-dm-col=c3]').inner_text()=='4,35\u202f%'
        node.locator('td[data-dm-row=r2][data-dm-col=c1]').dblclick()
        page.keyboard.press('Control+a')
        page.keyboard.insert_text('FUND_A Excel reel')
        page.keyboard.press('Escape')
        edited=tables(save(page,pid))[0]
        assert values(edited)[1][0]=='FUND_A Excel reel'
        page.reload()
        page.wait_for_selector('.dm-workspace-slide .dm-workspace-el--table')
        assert tables(save(page,pid))[0]==edited
        proof={'producer':'Microsoft Excel Windows','version':str(excel.Version),'excel_pid':excel_pid,'copy':copy_method,'paste':'trusted browser Ctrl+V','rows':4,'columns':3,'edit_save_f5':'PASS'}
        (tmp_path/'excel-real.json').write_text(json.dumps(proof,indent=2),encoding='utf-8')
    finally:
        pythoncom.CoInitialize()
        try:
            if previous_clip is not None and clip_sequence is not None and win32clipboard.GetClipboardSequenceNumber()==clip_sequence:
                try:pythoncom.OleSetClipboard(previous_clip)
                except pythoncom.com_error:pass
        finally:
            if owned:
                try:
                    if wb is not None:wb.Close(False)
                finally:excel.Quit()
            pythoncom.CoUninitialize()
