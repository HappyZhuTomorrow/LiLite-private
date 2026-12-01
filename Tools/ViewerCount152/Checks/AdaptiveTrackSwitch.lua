-- Desktop libmpv integration fixture. Property writes are the same client API
-- as the iOS controller; CUDA, VideoToolbox, and a physical AO are unnecessary here.
local mp = require 'mp'
local utils = require 'mp.utils'
local options = require 'mp.options'
local cfg = { report = 'adaptive.jsonl', change = false }
options.read_options(cfg, 'adaptive')
local file = assert(io.open(cfg.report, 'w'))
local function record(value)
    file:write(utils.format_json(value) .. '\n')
    file:flush()
end

local videos = {}
mp.register_event('file-loaded', function()
    local tracks = mp.get_property_native('track-list')
    record({tracks = tracks})
    for _, track in ipairs(tracks) do
        if track.type == 'video' then videos[track['demux-w']] = track.id end
    end
end)
mp.observe_property('video-params/w', 'number', function(_, width)
    if width then record({width = width}) end
end)
mp.register_event('seek', function() record({event = 'seek'}) end)
mp.register_event('playback-restart', function() record({event = 'restart'}) end)

local stage = 1
mp.observe_property('time-pos', 'number', function(_, pos)
    if not pos then return end
    if stage == 1 and pos >= 2.2 then
        stage = 2
        if cfg.change then mp.set_property_number('vid', assert(videos[854])) end
    elseif stage == 2 and pos >= 4.8 then
        stage = 3
        if cfg.change then mp.set_property_number('vid', assert(videos[1920])) end
    end
end)
mp.register_event('end-file', function(event) record({ending = event.reason}) end)
