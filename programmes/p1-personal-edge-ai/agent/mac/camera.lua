-- Runs inside OBS: switches its virtual camera on once OBS is ready, so nobody has to click.
-- OBS's own option --startvirtualcam tries too early on macOS and gives up.
local tries = 0

local function switch_on()
  tries = tries + 1
  if obslua.obs_frontend_virtualcam_active() or tries > 5 then
    obslua.timer_remove(switch_on)
  else
    obslua.obs_frontend_start_virtualcam()
  end
end

function script_description()
  return "Cauta: switches the virtual camera on by itself."
end

function script_load()
  obslua.timer_add(switch_on, 2500)
end
