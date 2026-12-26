$content = Get-Content 'C:\Users\vedanth j gowda\Desktop\projects\school_erp\core\views.py' -Raw
$content = $content -replace '\{\%', '{{%'
$content = $content -replace '%\}', '%}}'
Set-Content -Path 'C:\Users\vedanth j gowda\Desktop\projects\school_erp\core\views.py' -Value $content
