idf_component_register(SRCS "node.c" "radio.c" "afe.c" INCLUDE_DIRS "."
    REQUIRES driver esp_driver_usb_serial_jtag esp_timer esp_wifi esp_netif nvs_flash bt lwip esp_event)
