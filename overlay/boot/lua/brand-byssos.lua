-- Marchio di ByssOS mostrato nel menu del boot loader.
-- Viene caricato perche' /boot/loader.conf contiene loader_brand="byssos".

local drawer = require("drawer")

local byssos_brand = {
[[ ____                      ___   ____  ]],
[[| __ )  _   _  ___  ___   / _ \ / ___| ]],
[[|  _ \ | | | |/ __|/ __| | | | |\___ \ ]],
[[| |_) || |_| |\__ \\__ \ | |_| | ___) |]],
[[|____/  \__, ||___/|___/  \___/ |____/ ]],
[[        |___/                          ]],
}

drawer.addBrand("byssos", {
	graphic = byssos_brand,
})

return true
