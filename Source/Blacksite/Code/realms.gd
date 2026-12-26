extends RefCounted
## Eight compass points shared by nine locations. At a destination its own
## threshold looks back into the Nexus, keeping all other worlds in place.
const LIST = [
    ["nexus", "Celestial Nexus", "5ddfff", "ebb668", "172535", "c9d7ee", "83b9fc", "c0d5ff", 0.0],
    ["orrery", "Solar Observatory", "ffd47e", "e3ab53", "4b3330", "efe4c8", "ffc982", "fff0d9", 0.146],
    ["forest", "Eternal Forest", "80ffd1", "dba15f", "172f28", "cdc69d", "61c289", "ffecca", -0.015],
    ["abyss", "Sunken Kingdom", "40efff", "86b4aa", "0b2b38", "97d1d0", "38badb", "98e9ff", -0.153],
    ["forge", "Infernal Forge", "ff7334", "ce804d", "2b1c20", "68534b", "ff682b", "ffa876", 0.034],
    ["citadel", "Sky Citadel", "93dfff", "d8aa5f", "1b3f57", "f2ebdb", "b8dbff", "fff1cd", 0.207],
    ["neon", "Neon Metropolis", "ff57bf", "8aafdd", "17162a", "43516c", "bc46ed", "72bbff", 0.12],
    ["frost", "Frozen Cathedral", "9abaff", "b0ccef", "24314e", "bddfe9", "6de2f0", "c6deff", 0.094],
    ["moon", "Lunar Sanctuary", "e598fa", "dcac86", "281e33", "d6c9dd", "c39ee1", "e5d6ff", -0.009]
]
const GLYPHS = [8, 12, 5, 6, 4, 7, 3, 6, 9]
static func key(i:int)->String:return LIST[i][0]
static func title(i:int)->String:return LIST[i][1]
static func sigil(i:int)->Color:return Color(LIST[i][2])
static func gold(i:int)->Color:return Color(LIST[i][3])
static func stone(i:int)->Color:return Color(LIST[i][4])
static func ivory(i:int)->Color:return Color(LIST[i][5])
static func glow(i:int)->Color:return Color(LIST[i][6])
static func sun(i:int)->Color:return Color(LIST[i][7])
static func heading(i:int)->float:return LIST[i][8]
static func gate_light(i:int)->Color:
    return [Color("70e5ff"),Color("ffe395"),Color("42e5af"),Color("32c6ff"),Color("ff6732"),Color("67abff"),Color("fa61be"),Color("9591ff"),Color("ba71fe")][i]
