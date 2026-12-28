import os
import sys
import platform
import subprocess
from datetime import datetime
from xml.sax.saxutils import escape
from reportlab.lib.units import mm
from reportlab.platypus import BaseDocTemplate, PageTemplate, Frame, Table, TableStyle, Paragraph, Spacer, Image, HRFlowable
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib import colors

# Import your config settings
from config import STORE_NAME, STORE_ADDRESS, STORE_PHONE, COMPANY_WATERMARK, CURRENCY_SYMBOL, RECEIPT_FOOTER, STORE_LOGO_PATH

PAY_LABELS = {'cash': 'Cash', 'pos': 'POS', 'transfer': 'Transfer'}


class ReceiptPrinter:
    PAPER_WIDTH_MM = 80   # change to 58 if your paper roll is 58mm wide

    def __init__(self, receipts_dir="receipts"):
        self.receipts_dir = receipts_dir
        if not os.path.exists(receipts_dir):
            os.makedirs(receipts_dir)

    def generate_receipt(self, sale_data, items, customer_data=None, auto_print=False):
        """
        Generates the PDF receipt with logo, price column, and all details.
        Set auto_print=True ONLY when user confirms checkout/print
        """
        invoice_id = sale_data.get('invoice_id', '0000')
        filename = os.path.join(self.receipts_dir, f"receipt_{invoice_id}.pdf")
        
        # Paper settings (PAPER_WIDTH_MM is at the top of the class)
        page_width = self.PAPER_WIDTH_MM * mm
        # Thermal printers cannot print to the edge: 80mm prints 72mm, 58mm prints 48mm
        content_width = (72 if self.PAPER_WIDTH_MM >= 80 else 48) * mm
        side_margin = (page_width - content_width) / 2

        styles = getSampleStyleSheet()
        base = ParagraphStyle('Base', parent=styles['Normal'], fontName='Helvetica',
                              fontSize=8, leading=10, textColor=colors.black)
        center = ParagraphStyle('Center', parent=base, alignment=TA_CENTER)
        right = ParagraphStyle('Right', parent=base, alignment=TA_RIGHT)
        title = ParagraphStyle('Title', parent=center, fontName='Helvetica-Bold',
                               fontSize=12, leading=14)

        def rule():
            return HRFlowable(width='100%', thickness=0.8, color=colors.black,
                              spaceBefore=2*mm, spaceAfter=2*mm)

        story = []

        # ===== LOGO =====
        try:
            if getattr(sys, 'frozen', False):
                base_path = sys._MEIPASS
            else:
                base_path = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

            logo_path = os.path.join(base_path, STORE_LOGO_PATH)

            if os.path.exists(logo_path):
                logo = Image(logo_path, width=20*mm, height=20*mm, kind='proportional')
                logo.hAlign = 'CENTER'
                story.append(logo)
                story.append(Spacer(1, 2*mm))
        except Exception as e:
            print(f"Warning: Could not load logo: {e}")

        # ===== STORE HEADER =====
        story.append(Paragraph(escape(STORE_NAME), title))
        story.append(Paragraph(f"{escape(STORE_ADDRESS)}<br/>Tel: {escape(STORE_PHONE)}", center))
        story.append(rule())

        # ===== INVOICE AND CUSTOMER INFO =====
        info = [f"Invoice: {escape(str(sale_data['invoice_id']))}",
                f"Date: {escape(str(sale_data['sale_date']))}",
                f"Cashier: {escape(str(sale_data['cashier_name']))}"]
        if customer_data:
            info.append(f"Customer: {escape(str(customer_data['name']))}")
            info.append(f"Code: {escape(str(customer_data['customer_code']))}")
            info.append(f"Phone: {escape(str(customer_data.get('phone_number') or 'N/A'))}")
        story.append(Paragraph("<br/>".join(info), base))
        story.append(rule())

        # ===== ITEMS: full name on one line, qty x price and total below =====
        rows, commands = [], [
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
            ('LEFTPADDING', (0, 0), (-1, -1), 0),
            ('RIGHTPADDING', (0, 0), (-1, -1), 0),
            ('TOPPADDING', (0, 0), (-1, -1), 0),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 1),
        ]
        for item in items:
            n = len(rows)
            rows.append([Paragraph(escape(str(item['item_name'])), base), ''])
            rows.append([Paragraph(f"{item['quantity']} x {item['unit_price']:,.2f}", base),
                         Paragraph(f"{item['total_price']:,.2f}", right)])
            commands.append(('SPAN', (0, n), (1, n)))
            commands.append(('BOTTOMPADDING', (0, n + 1), (-1, n + 1), 4))

        half = content_width / 2
        table = Table(rows, colWidths=[half, half])
        table.setStyle(TableStyle(commands))
        story.append(table)
        story.append(rule())

        # ===== TOTAL =====
        total = Table([['TOTAL (N)', f"{sale_data['grand_total']:,.2f}"]], colWidths=[half * 0.8, half * 1.2])
        total.setStyle(TableStyle([
            ('FONTNAME', (0, 0), (-1, -1), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('ALIGN', (1, 0), (1, 0), 'RIGHT'),
            ('LEFTPADDING', (0, 0), (-1, -1), 0),
            ('RIGHTPADDING', (0, 0), (-1, -1), 0),
        ]))
        story.append(total)
        payments = sale_data.get('payments')
        if payments:
            lines = [f"{PAY_LABELS.get(m, m)}: {a:,.2f}" for m, a in payments]
            if sale_data.get('change_given'):
                lines.append(f"Change: {sale_data['change_given']:,.2f}")
            story.append(Spacer(1, 1*mm))
            story.append(Paragraph("<br/>".join(lines), right))
        story.append(rule())

        # ===== FOOTER =====
        story.append(Paragraph(RECEIPT_FOOTER.replace("\n", "<br/>"), center))
        story.append(Spacer(1, 2*mm))
        story.append(Paragraph(f"<i>{escape(COMPANY_WATERMARK)}</i>", center))

        # Make the page exactly as long as the receipt
        story_height = sum(f.wrap(content_width, 10000*mm)[1]
                           + f.getSpaceBefore() + f.getSpaceAfter() for f in story)
        page_height = max(story_height + 10*mm, page_width + 1*mm)  # stays portrait

        doc = BaseDocTemplate(filename, pagesize=(page_width, page_height))
        frame = Frame(side_margin, 0, content_width, page_height,
                      leftPadding=0, rightPadding=0, topPadding=2*mm, bottomPadding=6*mm)
        doc.addPageTemplates([PageTemplate(frames=[frame])])
        doc.build(story)

        # ===== AUTO-PRINT ONLY IF CONFIRMED =====
        if auto_print:
            print_success = self.print_receipt(filename)
            if print_success:
                print(f"Receipt printed: {filename}")
            else:
                print(f"Print failed, saved: {filename}")
        
        return filename

    def print_receipt(self, filepath):
        """
        Silent auto-print without Edge popup.
        Uses win32api if available, falls back to subprocess
        """
        if platform.system() == "Windows":
            try:
                # METHOD 1: Direct print with win32api (NO POPUP)
                import win32api
                import win32print
                
                printer_name = win32print.GetDefaultPrinter()
                win32api.ShellExecute(0, "print", filepath, None, ".", 0)
                print(f"Printing to: {printer_name}")
                return True
                
            except ImportError:
                print("win32api not found. Install: pip install pywin32")
                print("Using fallback method (may show Edge briefly)...")
                
                # METHOD 2: Fallback (may show Edge popup briefly)
                try:
                    os.startfile(filepath, "print")
                    return True
                except Exception as e:
                    print(f"Print error: {e}")
                    return False
                    
            except Exception as e:
                print(f"Print error: {e}")
                return False
        else:
            # Linux/Mac
            try:
                subprocess.run(["lp", filepath], check=True)
                return True
            except Exception as e:
                print(f"Print error: {e}")
                return False