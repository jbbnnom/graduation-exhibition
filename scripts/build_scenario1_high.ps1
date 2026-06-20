$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$netDir = Join-Path $root "scenarios\\net"
$outputNet = Join-Path $netDir "scenario1_high.net.xml"

netconvert `
  --node-files (Join-Path $netDir "scenario1_high.nod.xml") `
  --edge-files (Join-Path $netDir "scenario1_high.edg.xml") `
  --connection-files (Join-Path $netDir "scenario1_high.con.xml") `
  --tllogic-files (Join-Path $netDir "scenario1_high.tll.xml") `
  --output-file $outputNet

Write-Host "Built SUMO network:" $outputNet
