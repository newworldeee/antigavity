#Requires -RunAsAdministrator
$ErrorActionPreference = 'Stop'

$backupPath = 'D:\project\antigravity\scripts\path_backup.txt'
$anacondaEntries = @(
    'D:\anaconda',
    'D:\anaconda\Scripts',
    'D:\anaconda\Library\bin'
)

function Normalize-PathEntry([string]$p) {
    return $p.Trim().TrimEnd('\').ToLowerInvariant()
}

$targetSet = @{}
foreach ($e in $anacondaEntries) {
    $targetSet[(Normalize-PathEntry $e)] = $true
}

$machineKey = [Microsoft.Win32.Registry]::LocalMachine.OpenSubKey(
    'SYSTEM\CurrentControlSet\Control\Session Manager\Environment', $true
)
$userKey = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey('Environment', $true)

try {
    $rawMachine = $machineKey.GetValue('Path', '', [Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames)
    $rawUser = $userKey.GetValue('Path', '', [Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames)

    # Save backup first so changes are 100% reversible
    @(
        "Backup Time: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')"
        "=== RAW MACHINE PATH ==="
        $rawMachine
        ""
        "=== RAW USER PATH ==="
        $rawUser
    ) | Set-Content -Path $backupPath -Encoding UTF8

    $machineList = @($rawMachine -split ';' | Where-Object { $_.Trim() -ne '' })
    $removed = @()
    $newMachineList = @()
    foreach ($item in $machineList) {
        if ($targetSet.ContainsKey((Normalize-PathEntry $item))) {
            $removed += $item
        } else {
            $newMachineList += $item
        }
    }

    if ($newMachineList.Count -lt 5) {
        throw "Safety abort: resulting Machine PATH looks unexpectedly short ($($newMachineList.Count) entries)."
    }

    $userList = @($rawUser -split ';' | Where-Object { $_.Trim() -ne '' })
    $existingUserSet = @{}
    foreach ($item in $userList) {
        $existingUserSet[(Normalize-PathEntry $item)] = $true
    }

    foreach ($e in $anacondaEntries) {
        if (-not $existingUserSet.ContainsKey((Normalize-PathEntry $e))) {
            $userList += $e
        }
    }

    $newMachine = ($newMachineList -join ';')
    $newUser = ($userList -join ';')

    $machineKey.SetValue('Path', $newMachine, [Microsoft.Win32.RegistryValueKind]::ExpandString)
    $userKey.SetValue('Path', $newUser, [Microsoft.Win32.RegistryValueKind]::ExpandString)

    # Broadcast WM_SETTINGCHANGE so new terminals immediately pick up the updated PATH
    Add-Type -Namespace Win32 -Name NativeMethods -MemberDefinition @'
        [DllImport("user32.dll", SetLastError = true, CharSet = CharSet.Auto)]
        public static extern IntPtr SendMessageTimeout(
            IntPtr hWnd, uint Msg, UIntPtr wParam, string lParam,
            uint fuFlags, uint uTimeout, out UIntPtr lpdwResult);
'@
    $result = [UIntPtr]::Zero
    [Win32.NativeMethods]::SendMessageTimeout(
        [IntPtr]0xffff, 0x001A, [UIntPtr]::Zero, 'Environment', 2, 5000, [ref]$result
    ) | Out-Null

    Write-Host "SUCCESS: Moved $($removed.Count) Anaconda entries from Machine PATH to the end of User PATH."
    Write-Host "Backup saved to: $backupPath"
}
finally {
    if ($machineKey) { $machineKey.Close() }
    if ($userKey) { $userKey.Close() }
}
