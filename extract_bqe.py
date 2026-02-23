#!/usr/bin/env python3
import os
import sys
import subprocess
import time
import webbrowser
import re
import signal

# Configuration
REPO_ROOT = os.getcwd()
BOUNDS_SCRIPT = os.path.join(REPO_ROOT, "src/isometric_nyc/generation/create_bounds.py")
EXPORT_SCRIPT = os.path.join(REPO_ROOT, "src/isometric_nyc/generation/export_tiles_for_app.py")

def check_files_exist():
    """Ensure we are in the right directory."""
    if not os.path.exists(BOUNDS_SCRIPT) or not os.path.exists(EXPORT_SCRIPT):
        print(f"❌ Error: Could not find scripts at {REPO_ROOT}")
        print("Please run this script from the root of the isometric-nyc repository.")
        sys.exit(1)

def patch_create_bounds():
    """
    Patches create_bounds.py to add tooltips showing X,Y coordinates.
    """
    print("🔧 Patching create_bounds.py to show coordinate tooltips...")
    
    with open(BOUNDS_SCRIPT, 'r') as f:
        content = f.read()

    # The Javascript line we want to replace
    # We look for the standard line and replace it with one containing .bindTooltip
    # Note: The file uses Python f-strings with double braces {{ }} for JS blocks
    
    target_line = "L.polygon(q.corners, quadrantStyle).addTo(tilesLayer);"
    
    # Replacement line including the tooltip logic
    # We use \` for JS backticks and {{ }} for JS object braces in the python f-string
    replacement_line = "L.polygon(q.corners, quadrantStyle).bindTooltip(`{q.x}, {q.y}`, { permanent: false, direction: 'center' }).addTo(tilesLayer);"
    
    # In the source file (which is an f-string), JS variables like q.x need {q.x} 
    # but strictly speaking, inside the JS string literal in the HTML output it should be ${q.x}.
    # However, looking at the provided file content, the f-string generates HTML.
    # The variable `q` is a JS variable. The Python f-string should output JS template literals.
    # Correct Python source representation for JS template literal: \`{{q.x}}, {{q.y}}\`
    # Correct Python source representation for JS object: {{ ... }}
    
    # Let's perform a safer check-and-replace
    if "bindTooltip" in content:
        print("   ✓ Already patched.")
        return

    # Construct the regex to find the line accurately within the indentation
    # We target the line inside the forEach loop
    pattern = r"(L\.polygon\(q\.corners, quadrantStyle\))(\.addTo\(tilesLayer\);)"
    
    # We want to insert the bindTooltip call between the groups
    # JS Template literal in Python f-string context: \`{{q.x}}, {{q.y}}\`
    tooltip_code = r".bindTooltip(`{q.x}, {q.y}`, { permanent: false, direction: 'center' })"
    
    new_content = re.sub(pattern, r"\1" + tooltip_code + r"\2", content)
    
    if new_content != content:
        with open(BOUNDS_SCRIPT, 'w') as f:
            f.write(new_content)
        print("   ✓ Patch applied successfully.")
    else:
        print("   ⚠️ Warning: Could not locate target line to patch. Tooltips might not appear.")

def patch_export_script(enable_clean_mode):
    """
    Patches export_tiles_for_app.py to enable or disable writing black tiles.
    """
    print(f"🔧 {'Enabling' if enable_clean_mode else 'Disabling'} clean export mode...")
    
    with open(EXPORT_SCRIPT, 'r') as f:
        lines = f.readlines()

    new_lines = []
    # We are looking for the 'output_path.write_bytes(black_tile_data)' line 
    # specifically inside the 'if data is None:' block (not the padding block)
    
    inside_missing_block = False
    
    for line in lines:
        stripped = line.strip()
        
        # Detect if we are inside the missing tile block
        if "if data is None:" in stripped:
            inside_missing_block = True
        elif inside_missing_block and ("else:" in stripped or "exported +=" in stripped):
            inside_missing_block = False
            
        # Modify the specific write line
        if inside_missing_block and "output_path.write_bytes(black_tile_data)" in stripped:
            if enable_clean_mode:
                if not stripped.startswith("#"):
                    # Comment it out
                    line = line.replace("output_path", "# output_path")
            else:
                if stripped.startswith("#"):
                    # Uncomment it
                    line = line.replace("# output_path", "output_path").replace("#output_path", "output_path")
        
        new_lines.append(line)

    with open(EXPORT_SCRIPT, 'w') as f:
        f.writelines(new_lines)
    print("   ✓ Export script updated.")

def run_workflow():
    check_files_exist()
    patch_create_bounds()

    print("\n" + "="*60)
    print("🚀 STEP 1: LOCATE THE BQE CORRIDOR")
    print("="*60)
    print("I will launch the map editor. Please follow these steps:")
    print("  1. The browser will open to http://localhost:8765")
    print("  2. Pan the map to find the Brooklyn-Queens Expressway.")
    print("  3. Hover over the TOP-LEFT tile of your desired area to see coordinates (e.g., -10, 50).")
    print("  4. Hover over the BOTTOM-RIGHT tile (e.g., 20, 80).")
    print("  5. Return to this terminal and press Enter to continue.")
    print("="*60 + "\n")

    # Start the bounds editor server in the background
    server_process = subprocess.Popen(
        ["uv", "run", "python", "src/isometric_nyc/generation/create_bounds.py", "generations/nyc"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL
    )

    # Wait a moment for server to spin up
    time.sleep(3)
    webbrowser.open("http://localhost:8765")

    try:
        input("Press Enter once you have identified the coordinates...")
    except KeyboardInterrupt:
        server_process.terminate()
        print("\nExiting.")
        sys.exit(0)

    # Get coordinates
    print("\n📝 Enter the coordinates you found:")
    tl_input = input("   Top-Left (x,y) [e.g. -12,30]: ").strip()
    br_input = input("   Bottom-Right (x,y) [e.g. 5,45]: ").strip()

    # Stop the map server
    print("🛑 Stopping map server...")
    server_process.terminate()
    server_process.wait()

    if not tl_input or not br_input:
        print("❌ Error: Coordinates are required.")
        sys.exit(1)

    print("\n" + "="*60)
    print("🚀 STEP 2: EXPORT TILES")
    print("="*60)
    
    clean_export = input("Do you want a 'Clean Export' (skip black tiles for ungenerated areas)? [y/N]: ").lower() == 'y'
    
    if clean_export:
        patch_export_script(enable_clean_mode=True)
    
    print(f"\n📦 Exporting tiles from {tl_input} to {br_input}...")
    try:
        subprocess.run([
            "uv", "run", "python", "src/isometric_nyc/generation/export_tiles_for_app.py",
            "generations/nyc",
            "--tl", tl_input,
            "--br", br_input
        ], check=True)
        print("\n✅ Export complete!")
        print(f"   Check src/app/public/tiles/0/ for your tiles.")
        
    except subprocess.CalledProcessError as e:
        print(f"\n❌ Error during export: {e}")
    finally:
        # Revert changes to export script if we modified it
        if clean_export:
            print("\n🧹 Reverting changes to export script...")
            patch_export_script(enable_clean_mode=False)

if __name__ == "__main__":
    try:
        run_workflow()
    except KeyboardInterrupt:
        print("\n\n👋 Script interrupted.")
        sys.exit(0)
```

### How to use this script

1.  **Save the file**: Create a new file named `extract_bqe.py` in your `/Users/liamblank/Downloads/isometric-nyc-main` folder and paste the code above into it.
2.  **Run it**:
    ```bash
    cd /Users/liamblank/Downloads/isometric-nyc-main
    python3 extract_bqe.py