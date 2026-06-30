#!/usr/bin/env powershell
# PowerShell test script for Receipt OCR endpoint with real image

param(
    [string]$ImagePath = "C:\Users\ADMIN\Downloads\F0XmNHyXsAEnUOC.jpg"
)

Write-Host "Testing Receipt OCR Endpoint" -ForegroundColor Cyan
Write-Host "========================================`n" -ForegroundColor Cyan

# Check if file exists
if (-not (Test-Path $ImagePath)) {
    Write-Host "❌ Image file not found: $ImagePath" -ForegroundColor Red
    Write-Host "`nUsage: .\test_receipt.ps1 -ImagePath 'C:\path\to\receipt.jpg'" -ForegroundColor Yellow
    exit 1
}

Write-Host "📸 Using image: $ImagePath" -ForegroundColor Green

# Create multipart form data manually
$FilePath = (Get-Item $ImagePath).FullName
$FileStream = [System.IO.File]::OpenRead($FilePath)
$FileName = [System.IO.Path]::GetFileName($FilePath)
$Boundary = [System.Guid]::NewGuid().ToString()
$LF = "`r`n"

# Build multipart form
$BodyBuilder = [System.Text.StringBuilder]::new()
$null = $BodyBuilder.Append("--$Boundary$LF")
$null = $BodyBuilder.Append("Content-Disposition: form-data; name=`"file`"; filename=`"$FileName`"$LF")
$null = $BodyBuilder.Append("Content-Type: application/octet-stream$LF$LF")

$BodyPrefix = [System.Text.Encoding]::UTF8.GetBytes($BodyBuilder.ToString())
$BodySuffix = [System.Text.Encoding]::UTF8.GetBytes("$LF--$Boundary--$LF")

$RequestStream = [System.IO.MemoryStream]::new()
$RequestStream.Write($BodyPrefix, 0, $BodyPrefix.Length)
$FileStream.CopyTo($RequestStream)
$RequestStream.Write($BodySuffix, 0, $BodySuffix.Length)
$RequestStream.Position = 0

$FileStream.Close()

try {
    Write-Host "`n📡 Sending request to API..." -ForegroundColor Cyan
    Write-Host "URL: http://127.0.0.1:8000/api/v1/process-receipt`n" -ForegroundColor Gray
    
    $response = Invoke-WebRequest `
        -Uri "http://127.0.0.1:8000/api/v1/process-receipt" `
        -Method POST `
        -ContentType "multipart/form-data; boundary=$Boundary" `
        -Body $RequestStream.ToArray() `
        -TimeoutSec 120 `
        -ErrorAction Stop
    
    Write-Host "✅ Response Status: $($response.StatusCode)" -ForegroundColor Green
    
    $data = $response.Content | ConvertFrom-Json
    
    # Extract response data from orchestration endpoint
    $parsedItems = $data.parsed_items
    $matchedItems = $data.matched_items
    $cartItems = $data.cart_items_added
    
    Write-Host "`n" -ForegroundColor Green
    Write-Host "═══════════════════════════════════════" -ForegroundColor Cyan
    Write-Host "       RECEIPT PROCESSING RESULTS      " -ForegroundColor Cyan
    Write-Host "═══════════════════════════════════════" -ForegroundColor Cyan
    
    Write-Host "`n📊 Processing Summary:" -ForegroundColor Yellow
    Write-Host "  Items Parsed: $($parsedItems.Count)" -ForegroundColor White
    Write-Host "  SKU Matches: $($matchedItems.Count)" -ForegroundColor White
    Write-Host "  Cart Items Added: $($cartItems.Count)" -ForegroundColor White
    Write-Host "  Execution Time: $($data.execution_time_seconds)s" -ForegroundColor White
    
    if ($data.needs_user_clarification) {
        Write-Host "`n⚠️  User Confirmation Needed:" -ForegroundColor Yellow
        Write-Host "  Reason: $($data.clarification_reason)" -ForegroundColor Yellow
    }
    
    Write-Host "`n📋 Parsed Items ($($parsedItems.Count)):" -ForegroundColor Yellow
    if ($parsedItems.Count -eq 0) {
        Write-Host "  (No items extracted)" -ForegroundColor Gray
    } else {
        $parsedItems | ForEach-Object -Begin { $i = 1 } -Process {
            Write-Host "  $i. $($_.name) (Qty: $($_.quantity) $($_.unit))" -ForegroundColor White
            if ($_.confidence) {
                Write-Host "     Confidence: $($_.confidence * 100)%" -ForegroundColor Gray
            }
            if ($_.category) {
                Write-Host "     Category: $($_.category)" -ForegroundColor Gray
            }
            $i++
        }
    }
    
    Write-Host "`n🔍 SKU Matches ($($matchedItems.Count)):" -ForegroundColor Yellow
    if ($matchedItems.Count -eq 0) {
        Write-Host "  (No SKU matches)" -ForegroundColor Gray
    } else {
        $matchedItems | ForEach-Object -Begin { $i = 1 } -Process {
            $action = $_.action
            Write-Host "  $i. [$action] $($_.selected_sku.name)" -ForegroundColor White
            Write-Host "     Match Score: $($_.confidence) | $($_.reason)" -ForegroundColor Gray
            $i++
        }
    }
    
    Write-Host "`n" -ForegroundColor Green
    Write-Host "═══════════════════════════════════════" -ForegroundColor Cyan
    Write-Host "✅ Receipt processing completed successfully!" -ForegroundColor Green
    Write-Host "═══════════════════════════════════════" -ForegroundColor Cyan
    
} catch {
    Write-Host "❌ Error: $($_.Exception.Message)" -ForegroundColor Red
    
    if ($_.Exception.Response) {
        Write-Host "   Status Code: $($_.Exception.Response.StatusCode)" -ForegroundColor Red
        try {
            $errorContent = $_.ErrorDetails.Message | ConvertFrom-Json
            Write-Host "   Error Detail: $($errorContent.detail)" -ForegroundColor Red
        } catch {
            Write-Host "   Response: $($_.ErrorDetails)" -ForegroundColor Red
        }
    }
    
    exit 1
    
} finally {
    $RequestStream.Close()
}

Write-Host "`n"
