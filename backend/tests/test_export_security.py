import io
from openpyxl import load_workbook
from app.services.exports import generate_table_pdf, generate_table_excel


def test_spa_cannot_serve_files_outside_frontend(client):
    response = client.get('/%2e%2e%2f%2e%2e%2fbackend/requirements.txt')
    assert response.status_code == 404
    assert 'fastapi>=' not in response.text


def test_pdf_treats_user_markup_as_text():
    payload = '<img src="/this-is-not-an-authorized-report-image.png"/>'
    data = generate_table_pdf(payload, payload, [], ['Activity'], [[payload]], [payload])
    assert data.startswith(b'%PDF')


def test_excel_never_interprets_user_values_as_formulas():
    value = '=HYPERLINK("https://example.invalid","test")'
    data = generate_table_excel('Test', value, [[value]], ['Description'], [[value]], [value])
    sheet = load_workbook(io.BytesIO(data), data_only=False).active
    values = [cell for row in sheet for cell in row if cell.value == value]
    assert len(values) == 4
    assert all(cell.data_type == 's' for cell in values)
