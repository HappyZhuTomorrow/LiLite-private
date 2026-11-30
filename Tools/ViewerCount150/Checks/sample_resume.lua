local mp = require 'mp'
local opts = {mode = 'reselect', output = 'result.json'}
require 'mp.options'.read_options(opts, 'bench')
local record = {samples = {}, events = {}}
local start = mp.get_time()
local function stamp() return mp.get_time() - start end
local initialized = false
for _, name in ipairs({'seek', 'playback-restart', 'audio-reconfig', 'video-reconfig'}) do
    mp.register_event(name, function(e) table.insert(record.events, {stamp(), e.event}) end)
end
mp.register_event('playback-restart', function()
    if initialized then return end
    initialized = true
    start = mp.get_time()
    mp.add_periodic_timer(.01, function()
        table.insert(record.samples, {stamp(), mp.get_property_number('audio-pts', -999),
            mp.get_property_number('time-pos', -999), mp.get_property_number('avsync', -999)})
    end)
    mp.add_timeout(.6, function()
        if opts.mode ~= 'continuous' then mp.set_property('vid', 'no') end
    end)
    mp.add_timeout(2.6, function()
        local pos = mp.get_property_number('time-pos')
        record.restore = stamp()
        mp.msg.warn('DETAIL-RESTORE')
        if opts.mode ~= 'continuous' then mp.set_property('vid', 'auto') end
        if opts.mode == 'seek' then mp.commandv('seek', pos, 'absolute+exact') end
    end)
    mp.add_timeout(6.4, function()
        local out = assert(io.open(opts.output, 'w'))
        out:write(require'mp.utils'.format_json(record))
        out:close()
        mp.commandv('quit')
    end)
end)
