@echo off
rem  Exports the analysed project as text: out\ghidra\export\decomp.c, functions.tsv, strings.tsv
setlocal
cd /d "%~dp0..\.."
for /d %%J in ("%CD%\..\Yamato PS2\Game 1\devtools\jdk-21*") do set "JAVA_HOME=%%J"
set "GHIDRA=%CD%\..\Yamato PS2\Game 1\devtools\ghidra_12.1.4_PUBLIC"
call "%GHIDRA%\support\analyzeHeadless.bat" "%CD%\out\ghidra" harlock ^
    -process SLPS_257.46 -noanalysis -readOnly ^
    -scriptPath "%CD%\tools\re\ghidra" -postScript ExportAll.java "%CD%\out\ghidra\export" ^
    -log "%CD%\out\ghidra\export.log" || exit /b 1
exit /b 0
