// Copyright 2026 Iván Moreno Mendoza
// SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception

#include "register_types.h"

#include "core/class_db.h"
#include "mun_front_display.h"
#include "stream_peer_uds.h"

void register_mun_types() {
    ClassDB::register_class<StreamPeerUDS>();
    ClassDB::register_class<MunFrontDisplay>();
}

void unregister_mun_types() {
}
